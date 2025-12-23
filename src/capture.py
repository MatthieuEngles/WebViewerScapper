"""
Logique principale de capture et de crawling.
"""

import asyncio
import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

from playwright.async_api import async_playwright, Page, Browser, BrowserContext
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from .config import Config, ViewportConfig
from .auth import authenticate, check_auth_required


console = Console()


@dataclass
class CaptureResult:
    """Résultat d'une capture."""
    url: str
    viewport: str
    success: bool
    file_path: Optional[str] = None
    file_size: Optional[int] = None
    duration: float = 0.0
    error: Optional[str] = None


@dataclass
class CrawlResult:
    """Résultat du crawling."""
    urls_to_capture: list[str] = field(default_factory=list)
    urls_excluded: list[str] = field(default_factory=list)
    urls_external: list[str] = field(default_factory=list)
    urls_error: list[str] = field(default_factory=list)


@dataclass
class Report:
    """Rapport de capture."""
    start_time: datetime
    end_time: Optional[datetime] = None
    total_duration: float = 0.0
    captures: list[CaptureResult] = field(default_factory=list)
    crawl_result: Optional[CrawlResult] = None

    def to_dict(self, config: Config) -> dict:
        """Convertit le rapport en dictionnaire."""
        result = {
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "total_duration_seconds": self.total_duration,
            "summary": {
                "total_captures": len(self.captures),
                "successful": len([c for c in self.captures if c.success]),
                "failed": len([c for c in self.captures if not c.success]),
            },
        }

        if config.report.include_successful:
            result["successful_captures"] = [
                self._capture_to_dict(c, config) for c in self.captures if c.success
            ]

        if config.report.include_failed:
            result["failed_captures"] = [
                self._capture_to_dict(c, config) for c in self.captures if not c.success
            ]

        if self.crawl_result and config.report.include_excluded:
            result["excluded_urls"] = self.crawl_result.urls_excluded

        return result

    def _capture_to_dict(self, capture: CaptureResult, config: Config) -> dict:
        """Convertit une capture en dictionnaire."""
        data = {
            "url": capture.url,
            "viewport": capture.viewport,
            "success": capture.success,
        }

        if capture.file_path:
            data["file_path"] = capture.file_path

        if config.report.include_file_sizes and capture.file_size:
            data["file_size_bytes"] = capture.file_size

        if config.report.include_timing:
            data["duration_seconds"] = capture.duration

        if capture.error:
            data["error"] = capture.error

        return data

    def save(self, path: str | Path, config: Config) -> None:
        """Sauvegarde le rapport en JSON."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(config), f, indent=2, ensure_ascii=False)


class Crawler:
    """Crawler intelligent pour découvrir les URLs du site."""

    def __init__(self, config: Config):
        self.config = config
        self.base_url = config.site.base_url.rstrip("/")
        self.base_domain = urlparse(self.base_url).netloc
        self._visited: set[str] = set()
        self._exclude_patterns: list[re.Pattern] = []

        # Compiler les patterns d'exclusion
        for pattern in config.exclude_patterns:
            try:
                self._exclude_patterns.append(re.compile(pattern))
            except re.error as e:
                console.print(f"[yellow]Pattern regex invalide '{pattern}': {e}[/]")

    async def crawl(self, page: Page) -> CrawlResult:
        """
        Crawle le site pour découvrir toutes les URLs.

        Args:
            page: Page Playwright authentifiée

        Returns:
            Résultat du crawling avec les URLs classées
        """
        result = CrawlResult()

        # Ajouter les URLs prioritaires en premier
        urls_to_visit = list(self.config.priority_urls)

        # Ajouter l'URL de base si pas déjà présente
        if "/" not in urls_to_visit:
            urls_to_visit.insert(0, "/")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task("[cyan]Crawling du site...", total=None)

            while urls_to_visit and len(self._visited) < self.config.site.max_pages:
                url_path = urls_to_visit.pop(0)

                if url_path in self._visited:
                    continue

                self._visited.add(url_path)

                # Vérifier les exclusions
                if self._is_excluded(url_path):
                    result.urls_excluded.append(url_path)
                    progress.update(task, description=f"[dim]Exclu: {url_path}[/]")
                    continue

                full_url = f"{self.base_url}{url_path}"
                progress.update(task, description=f"[cyan]Crawling: {url_path}[/]")

                try:
                    response = await page.goto(full_url, wait_until="networkidle", timeout=self.config.site.timeout)

                    if response and response.status >= 400:
                        result.urls_error.append(url_path)
                        continue

                    result.urls_to_capture.append(url_path)

                    # Extraire les liens de la page
                    new_links = await self._extract_links(page)

                    for link in new_links:
                        if link not in self._visited and link not in urls_to_visit:
                            urls_to_visit.append(link)

                except Exception as e:
                    result.urls_error.append(url_path)
                    console.print(f"[red]Erreur sur {url_path}: {e}[/]")

        # Ajouter les URLs forcées
        for url in self.config.force_urls:
            if url not in result.urls_to_capture:
                result.urls_to_capture.append(url)

        return result

    def _is_excluded(self, url_path: str) -> bool:
        """Vérifie si une URL doit être exclue."""
        for pattern in self._exclude_patterns:
            if pattern.search(url_path):
                return True
        return False

    async def _extract_links(self, page: Page, include_anchors: bool = True) -> list[str]:
        """Extrait les liens internes d'une page."""
        links = []
        current_path = urlparse(page.url).path

        try:
            hrefs = await page.eval_on_selector_all(
                "a[href]",
                "elements => elements.map(e => e.getAttribute('href'))"
            )

            for href in hrefs:
                if not href:
                    continue

                # Ignorer javascript:, mailto:, tel:
                if href.startswith(("javascript:", "mailto:", "tel:")):
                    continue

                # Gérer les ancres sur la même page (ex: #pitch, #career)
                if href.startswith("#"):
                    if include_anchors and len(href) > 1:
                        # Ancre sur la page courante
                        path_with_anchor = f"{current_path}{href}"
                        links.append(path_with_anchor)
                    continue

                # Convertir en URL absolue puis en path
                absolute_url = urljoin(self.base_url, href)
                parsed = urlparse(absolute_url)

                # Vérifier que c'est le même domaine
                if parsed.netloc != self.base_domain:
                    continue

                # Normaliser le path
                path = parsed.path or "/"
                if not path.startswith("/"):
                    path = "/" + path

                # Inclure le fragment (ancre) si présent
                if include_anchors and parsed.fragment:
                    path = f"{path}#{parsed.fragment}"

                links.append(path)

        except Exception:
            pass

        return links


class ScreenshotCapture:
    """Capture de screenshots."""

    def __init__(self, config: Config):
        self.config = config
        self.base_url = config.site.base_url.rstrip("/")

    async def capture_urls(
        self,
        page: Page,
        urls: list[str],
        viewports: Optional[dict[str, ViewportConfig]] = None,
    ) -> list[CaptureResult]:
        """
        Capture les screenshots de plusieurs URLs.

        Args:
            page: Page Playwright
            urls: Liste des URLs à capturer
            viewports: Viewports à utiliser (par défaut: ceux activés dans la config)

        Returns:
            Liste des résultats de capture
        """
        if viewports is None:
            viewports = self.config.get_enabled_viewports()

        results = []
        total = len(urls) * len(viewports)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("[cyan]Capture en cours...", total=total)

            for viewport_name, viewport_config in viewports.items():
                # Configurer le viewport
                await page.set_viewport_size({
                    "width": viewport_config.width,
                    "height": viewport_config.height
                })

                for url_path in urls:
                    progress.update(
                        task,
                        description=f"[cyan]{viewport_name}: {url_path}[/]"
                    )

                    result = await self._capture_single(
                        page, url_path, viewport_name, viewport_config
                    )
                    results.append(result)

                    progress.advance(task)

        return results

    async def _capture_single(
        self,
        page: Page,
        url_path: str,
        viewport_name: str,
        viewport_config: ViewportConfig,
    ) -> CaptureResult:
        """Capture un screenshot d'une URL."""
        start_time = time.time()

        # Séparer le path et l'ancre
        if "#" in url_path:
            base_path, anchor = url_path.split("#", 1)
            full_url = f"{self.base_url}{base_path}#{anchor}"
        else:
            base_path = url_path
            anchor = None
            full_url = f"{self.base_url}{url_path}"

        try:
            # Navigation
            await page.goto(full_url, wait_until="networkidle", timeout=self.config.site.timeout)

            # Si on a une ancre, cliquer dessus pour activer l'onglet/tab
            if anchor:
                try:
                    # Essayer de cliquer sur le lien avec cette ancre
                    anchor_selector = f'a[href="#{anchor}"], a[href$="#{anchor}"]'
                    await page.click(anchor_selector, timeout=3000)
                    await asyncio.sleep(0.5)  # Attendre l'animation/transition
                except Exception:
                    pass  # L'ancre peut déjà être active

            # Attendre les sélecteurs configurés
            for selector in self.config.wait_for_selectors:
                try:
                    await page.wait_for_selector(selector, timeout=self.config.wait_timeout)
                except Exception:
                    pass

            # Exécuter les actions pré-capture
            await self._execute_pre_capture_actions(page)

            # Masquer les éléments configurés
            await self._hide_elements(page)

            # Supprimer les éléments configurés
            await self._remove_elements(page)

            # Attendre le délai configuré
            if self.config.capture.delay_after_load > 0:
                await asyncio.sleep(self.config.capture.delay_after_load / 1000)

            # Générer le chemin du fichier
            file_path = self._generate_file_path(url_path, viewport_name)

            # Créer le dossier parent
            Path(file_path).parent.mkdir(parents=True, exist_ok=True)

            # Capture
            screenshot_options = {
                "path": file_path,
                "full_page": self.config.capture.full_page,
            }

            if self.config.capture.format == "jpg":
                screenshot_options["type"] = "jpeg"
                screenshot_options["quality"] = self.config.capture.quality

            await page.screenshot(**screenshot_options)

            duration = time.time() - start_time
            file_size = os.path.getsize(file_path)

            return CaptureResult(
                url=url_path,
                viewport=viewport_name,
                success=True,
                file_path=file_path,
                file_size=file_size,
                duration=duration,
            )

        except Exception as e:
            duration = time.time() - start_time
            return CaptureResult(
                url=url_path,
                viewport=viewport_name,
                success=False,
                duration=duration,
                error=str(e),
            )

    async def _execute_pre_capture_actions(self, page: Page) -> None:
        """Exécute les actions pré-capture."""
        for action in self.config.pre_capture_actions:
            action_type = action.get("type")

            try:
                if action_type == "click":
                    selector = action.get("selector")
                    optional = action.get("optional", False)
                    try:
                        await page.click(selector, timeout=2000)
                    except Exception:
                        if not optional:
                            raise

                elif action_type == "wait":
                    duration = action.get("duration", 1000)
                    await asyncio.sleep(duration / 1000)

                elif action_type == "scroll":
                    direction = action.get("direction", "bottom")
                    if direction == "bottom":
                        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    elif direction == "top":
                        await page.evaluate("window.scrollTo(0, 0)")

                elif action_type == "evaluate":
                    script = action.get("script", "")
                    await page.evaluate(script)

            except Exception as e:
                console.print(f"[yellow]Action pré-capture échouée: {e}[/]")

    async def _hide_elements(self, page: Page) -> None:
        """Masque les éléments configurés."""
        for selector in self.config.hide_selectors:
            try:
                await page.evaluate(f"""
                    document.querySelectorAll('{selector}').forEach(el => {{
                        el.style.display = 'none';
                    }});
                """)
            except Exception:
                pass

    async def _remove_elements(self, page: Page) -> None:
        """Supprime les éléments configurés."""
        for selector in self.config.remove_selectors:
            try:
                await page.evaluate(f"""
                    document.querySelectorAll('{selector}').forEach(el => {{
                        el.remove();
                    }});
                """)
            except Exception:
                pass

    def _generate_file_path(self, url_path: str, viewport_name: str) -> str:
        """Génère le chemin du fichier de capture."""
        # Nettoyer le path pour en faire un nom de fichier
        clean_path = url_path.strip("/")
        if not clean_path:
            clean_path = "index"
        # Remplacer / et # par des underscores
        clean_path = clean_path.replace("/", "_").replace("#", "_")

        # Appliquer le template
        filename = self.config.capture.filename_template.format(
            viewport=viewport_name,
            path=clean_path,
            date=datetime.now().strftime("%Y-%m-%d"),
        )

        # Ajouter l'extension
        extension = self.config.capture.format
        if extension == "jpg":
            extension = "jpeg"

        return os.path.join(
            self.config.capture.output_dir,
            f"{filename}.{self.config.capture.format}"
        )


async def run_capture(
    config: Config,
    urls: Optional[list[str]] = None,
    viewport: Optional[str] = None,
    dry_run: bool = False,
    force_auth: bool = False,
    username: Optional[str] = None,
    password: Optional[str] = None,
) -> Report:
    """
    Exécute une session de capture complète.

    Args:
        config: Configuration
        urls: URLs spécifiques à capturer (sinon crawl)
        viewport: Viewport spécifique (sinon tous les activés)
        dry_run: Si True, liste les URLs sans capturer
        force_auth: Forcer l'authentification même si désactivée
        username: Nom d'utilisateur pour l'auth
        password: Mot de passe pour l'auth

    Returns:
        Rapport de capture
    """
    report = Report(start_time=datetime.now())

    async with async_playwright() as p:
        # Lancer le navigateur
        browser = await p.chromium.launch(
            headless=config.advanced.headless,
            slow_mo=config.advanced.slow_mo,
        )

        context = await browser.new_context(
            user_agent=config.advanced.user_agent,
            ignore_https_errors=config.advanced.ignore_https_errors,
            extra_http_headers=config.advanced.extra_headers or {},
        )

        page = await context.new_page()

        try:
            # Authentification
            if config.auth.enabled or force_auth:
                console.print("\n[bold cyan]Authentification...[/]")
                try:
                    await authenticate(page, config, username, password)
                    console.print("[green]✓ Connexion réussie![/]\n")
                except Exception as e:
                    console.print(f"[red]✗ Échec de l'authentification: {e}[/]\n")
                    raise

            # Crawling ou URLs spécifiques
            if urls:
                crawl_result = CrawlResult(urls_to_capture=urls)
            else:
                console.print("[bold cyan]Crawling du site...[/]")
                crawler = Crawler(config)
                crawl_result = await crawler.crawl(page)
                console.print(f"[green]✓ {len(crawl_result.urls_to_capture)} pages trouvées[/]\n")

            report.crawl_result = crawl_result

            # Dry run: afficher les URLs et sortir
            if dry_run:
                console.print("\n[bold]URLs à capturer:[/]")
                for url in crawl_result.urls_to_capture:
                    console.print(f"  [green]✓[/] {url}")

                if crawl_result.urls_excluded:
                    console.print("\n[bold]URLs exclues:[/]")
                    for url in crawl_result.urls_excluded:
                        console.print(f"  [dim]✗ {url}[/]")

                if crawl_result.urls_error:
                    console.print("\n[bold]URLs en erreur:[/]")
                    for url in crawl_result.urls_error:
                        console.print(f"  [red]✗ {url}[/]")

                report.end_time = datetime.now()
                report.total_duration = (report.end_time - report.start_time).total_seconds()
                return report

            # Sélection des viewports
            if viewport:
                if viewport == "all":
                    viewports = config.viewports
                elif viewport in config.viewports:
                    viewports = {viewport: config.viewports[viewport]}
                else:
                    console.print(f"[red]Viewport '{viewport}' non trouvé[/]")
                    viewports = config.get_enabled_viewports()
            else:
                viewports = config.get_enabled_viewports()

            # Capture
            console.print(f"[bold cyan]Capture de {len(crawl_result.urls_to_capture)} pages...[/]\n")
            capture = ScreenshotCapture(config)
            results = await capture.capture_urls(page, crawl_result.urls_to_capture, viewports)
            report.captures = results

        finally:
            await browser.close()

    report.end_time = datetime.now()
    report.total_duration = (report.end_time - report.start_time).total_seconds()

    # Sauvegarder le rapport
    if config.report.enabled:
        report.save(config.report.output, config)
        console.print(f"\n[dim]Rapport sauvegardé: {config.report.output}[/]")

    return report
