"""
CLI interactive avec Rich et Click.
"""

import asyncio
import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm
from rich.table import Table
from rich.text import Text

from .config import Config, load_config
from .capture import run_capture, CaptureResult


console = Console()


def show_banner():
    """Affiche la bannière de l'application."""
    banner = Text()
    banner.append("Screenshot Capture Tool", style="bold cyan")
    console.print(Panel(banner, padding=(1, 2)))


def show_config_summary(config: Config):
    """Affiche un résumé de la configuration."""
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Clé", style="dim")
    table.add_column("Valeur")

    table.add_row("Site", config.site.base_url)
    table.add_row("Max pages", str(config.site.max_pages))

    viewports_enabled = [name for name, vp in config.viewports.items() if vp.enabled]
    table.add_row("Viewports", ", ".join(viewports_enabled) or "aucun")

    table.add_row("Auth", "activée" if config.auth.enabled else "désactivée")
    table.add_row("Sortie", config.capture.output_dir)

    console.print(table)
    console.print()


def show_results(results: list[CaptureResult], duration: float):
    """Affiche les résultats de capture."""
    successful = [r for r in results if r.success]
    failed = [r for r in results if not r.success]

    console.print()

    # Tableau récapitulatif
    table = Table(title="Rapport", box=None)
    table.add_column("", style="bold")
    table.add_column("Valeur", justify="right")

    table.add_row("[green]✓ Capturées[/]", str(len(successful)))
    table.add_row("[red]✗ Erreurs[/]", str(len(failed)))
    table.add_row("[dim]⏱ Durée[/]", f"{duration:.1f}s")

    if successful:
        total_size = sum(r.file_size or 0 for r in successful)
        table.add_row("[dim]📁 Taille totale[/]", f"{total_size / 1024 / 1024:.1f} MB")

    console.print(Panel(table))

    # Liste des fichiers créés
    if successful:
        console.print("\n[bold]Fichiers créés:[/]")
        for r in successful[:10]:  # Limiter à 10
            console.print(f"  [green]•[/] {r.file_path}")
        if len(successful) > 10:
            console.print(f"  [dim]... et {len(successful) - 10} autres[/]")

    # Erreurs
    if failed:
        console.print("\n[bold red]Erreurs:[/]")
        for r in failed[:5]:
            console.print(f"  [red]✗[/] {r.url}: {r.error}")
        if len(failed) > 5:
            console.print(f"  [dim]... et {len(failed) - 5} autres[/]")


def interactive_menu(config: Config) -> Optional[str]:
    """Affiche le menu interactif et retourne le choix."""
    console.print()
    console.print("[bold]Que voulez-vous faire?[/]\n")
    console.print("  [cyan][1][/] Capturer tout le site")
    console.print("  [cyan][2][/] Capturer des pages spécifiques")
    console.print("  [cyan][3][/] Dry run (voir les URLs)")
    console.print("  [cyan][4][/] Configurer l'authentification")
    console.print("  [cyan][5][/] Gérer les exclusions")
    console.print("  [cyan][6][/] Voir la configuration")
    console.print("  [cyan][7][/] Quitter")
    console.print()

    choice = Prompt.ask(
        "[bold]Votre choix[/]",
        choices=["1", "2", "3", "4", "5", "6", "7"],
        default="1"
    )

    return choice


def edit_exclusions(config: Config) -> Config:
    """Permet d'éditer les exclusions."""
    console.print("\n[bold]Patterns d'exclusion actuels:[/]")
    for i, pattern in enumerate(config.exclude_patterns, 1):
        console.print(f"  {i}. {pattern}")

    console.print("\n[dim]Actions: [a]jouter, [s]upprimer, [r]etour[/]")
    action = Prompt.ask("Action", choices=["a", "s", "r"], default="r")

    if action == "a":
        pattern = Prompt.ask("Nouveau pattern (regex)")
        if pattern:
            config.exclude_patterns.append(pattern)
            console.print(f"[green]✓ Pattern ajouté[/]")

    elif action == "s":
        if config.exclude_patterns:
            idx = Prompt.ask(
                "Numéro à supprimer",
                choices=[str(i) for i in range(1, len(config.exclude_patterns) + 1)]
            )
            removed = config.exclude_patterns.pop(int(idx) - 1)
            console.print(f"[green]✓ Pattern supprimé: {removed}[/]")

    return config


def configure_auth(config: Config) -> Config:
    """Configure l'authentification de manière interactive."""
    console.print("\n[bold]Configuration de l'authentification[/]\n")

    config.auth.enabled = Confirm.ask("Activer l'authentification?", default=config.auth.enabled)

    if config.auth.enabled:
        config.auth.login_url = Prompt.ask(
            "URL de login",
            default=config.auth.login_url
        )
        config.auth.username_field = Prompt.ask(
            "Champ username (name ou id)",
            default=config.auth.username_field
        )
        config.auth.password_field = Prompt.ask(
            "Champ password (name ou id)",
            default=config.auth.password_field
        )
        config.auth.submit_selector = Prompt.ask(
            "Sélecteur du bouton submit",
            default=config.auth.submit_selector
        )
        config.auth.success_indicator = Prompt.ask(
            "Sélecteur indiquant le succès",
            default=config.auth.success_indicator
        )

        if Confirm.ask("Sauvegarder la configuration?", default=True):
            config_path = Path("screenshot_config.yaml")
            config.save_yaml(config_path)
            console.print(f"[green]✓ Configuration sauvegardée dans {config_path}[/]")

    return config


async def run_interactive(config: Config):
    """Exécute le mode interactif."""
    show_banner()
    show_config_summary(config)

    while True:
        choice = interactive_menu(config)

        if choice == "1":
            # Capturer tout
            if Confirm.ask("\nLancer la capture complète?", default=True):
                report = await run_capture(config)
                show_results(report.captures, report.total_duration)

        elif choice == "2":
            # Pages spécifiques
            urls_input = Prompt.ask(
                "\nURLs à capturer (séparées par des virgules)",
                default="/"
            )
            urls = [u.strip() for u in urls_input.split(",") if u.strip()]

            if urls and Confirm.ask(f"\nCapturer {len(urls)} page(s)?", default=True):
                report = await run_capture(config, urls=urls)
                show_results(report.captures, report.total_duration)

        elif choice == "3":
            # Dry run
            await run_capture(config, dry_run=True)

        elif choice == "4":
            # Config auth
            config = configure_auth(config)

        elif choice == "5":
            # Exclusions
            config = edit_exclusions(config)

        elif choice == "6":
            # Voir config
            show_config_summary(config)

            # Afficher plus de détails
            if Confirm.ask("Voir les détails complets?", default=False):
                console.print("\n[bold]Exclusions:[/]")
                for p in config.exclude_patterns:
                    console.print(f"  • {p}")

                console.print("\n[bold]URLs prioritaires:[/]")
                for u in config.priority_urls:
                    console.print(f"  • {u}")

                console.print("\n[bold]Sélecteurs à masquer:[/]")
                for s in config.hide_selectors:
                    console.print(f"  • {s}")

        elif choice == "7":
            console.print("\n[dim]Au revoir![/]")
            break


@click.command()
@click.option("-i", "--interactive", is_flag=True, help="Mode interactif avec menu")
@click.option("-c", "--config", "config_path", type=click.Path(exists=True), help="Fichier de configuration YAML")
@click.option("--url", help="URL de base (override config)")
@click.option("-o", "--output", help="Dossier de sortie")
@click.option("--viewport", help="Viewport à utiliser (desktop/tablet/mobile/all)")
@click.option("--dry-run", is_flag=True, help="Liste les URLs sans capturer")
@click.option("--auth", is_flag=True, help="Forcer l'authentification")
@click.option("--no-auth", is_flag=True, help="Désactiver l'authentification")
@click.option("--include", help="URLs spécifiques à capturer (séparées par des virgules)")
@click.option("--exclude", help="Patterns supplémentaires à exclure (séparés par des virgules)")
@click.option("-v", "--verbose", is_flag=True, help="Mode verbeux")
@click.option("--report", "report_path", type=click.Path(), help="Chemin du rapport JSON")
@click.option("--no-headless", is_flag=True, help="Afficher le navigateur")
def main(
    interactive: bool,
    config_path: Optional[str],
    url: Optional[str],
    output: Optional[str],
    viewport: Optional[str],
    dry_run: bool,
    auth: bool,
    no_auth: bool,
    include: Optional[str],
    exclude: Optional[str],
    verbose: bool,
    report_path: Optional[str],
    no_headless: bool,
):
    """
    Outil de capture de screenshots de sites web.

    Exemples:

        capture-site -i                    # Mode interactif

        capture-site                       # Capture avec config par défaut

        capture-site --dry-run             # Voir les URLs sans capturer

        capture-site --viewport mobile     # Capture mobile uniquement

        capture-site --include /,/about/   # Pages spécifiques
    """
    # Charger la configuration
    try:
        config = load_config(config_path)
    except FileNotFoundError as e:
        console.print(f"[red]Erreur: {e}[/]")
        console.print("[dim]Créez un fichier screenshot_config.yaml ou utilisez --config[/]")
        sys.exit(1)

    # Appliquer les overrides
    if url:
        config.site.base_url = url

    if output:
        config.capture.output_dir = output

    if no_auth:
        config.auth.enabled = False

    if exclude:
        for pattern in exclude.split(","):
            pattern = pattern.strip()
            if pattern:
                config.exclude_patterns.append(pattern)

    if report_path:
        config.report.output = report_path

    if no_headless:
        config.advanced.headless = False

    # Parser les URLs incluses
    urls = None
    if include:
        urls = [u.strip() for u in include.split(",") if u.strip()]

    # Mode interactif
    if interactive:
        asyncio.run(run_interactive(config))
        return

    # Mode direct
    show_banner()

    if verbose:
        show_config_summary(config)

    try:
        report = asyncio.run(run_capture(
            config,
            urls=urls,
            viewport=viewport,
            dry_run=dry_run,
            force_auth=auth,
        ))

        if not dry_run:
            show_results(report.captures, report.total_duration)

            # Code de sortie basé sur les erreurs
            failed = len([r for r in report.captures if not r.success])
            if failed > 0:
                sys.exit(1)

    except KeyboardInterrupt:
        console.print("\n[yellow]Capture interrompue[/]")
        sys.exit(130)
    except Exception as e:
        console.print(f"\n[red]Erreur: {e}[/]")
        if verbose:
            console.print_exception()
        sys.exit(1)


if __name__ == "__main__":
    main()
