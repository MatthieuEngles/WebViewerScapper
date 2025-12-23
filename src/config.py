"""
Gestion de la configuration YAML pour l'outil de capture.
"""

import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

import yaml


@dataclass
class ViewportConfig:
    """Configuration d'un viewport."""
    width: int
    height: int
    enabled: bool = True


@dataclass
class CaptureConfig:
    """Configuration de capture."""
    full_page: bool = True
    output_dir: str = "screenshots"
    format: str = "png"
    quality: int = 90
    delay_after_load: int = 500
    filename_template: str = "{viewport}/{path}"


@dataclass
class AuthConfig:
    """Configuration d'authentification."""
    enabled: bool = False
    type: str = "form"
    login_url: str = "/accounts/login/"
    username_field: str = "username"
    password_field: str = "password"
    submit_selector: str = "button[type='submit']"
    success_indicator: str = ".user-menu"
    failure_indicator: str = ".error-message"
    username: Optional[str] = None
    password: Optional[str] = None


@dataclass
class ReportConfig:
    """Configuration du rapport."""
    enabled: bool = True
    output: str = "screenshots/report.json"
    include_successful: bool = True
    include_failed: bool = True
    include_excluded: bool = True
    include_timing: bool = True
    include_file_sizes: bool = True


@dataclass
class AdvancedConfig:
    """Configuration avancée."""
    parallel_captures: int = 1
    user_agent: Optional[str] = None
    extra_headers: dict = field(default_factory=dict)
    ignore_https_errors: bool = False
    headless: bool = True
    slow_mo: int = 0


@dataclass
class SiteConfig:
    """Configuration du site."""
    base_url: str = "http://localhost:8000"
    max_pages: int = 100
    timeout: int = 30000


@dataclass
class Config:
    """Configuration principale."""
    site: SiteConfig = field(default_factory=SiteConfig)
    viewports: dict[str, ViewportConfig] = field(default_factory=dict)
    capture: CaptureConfig = field(default_factory=CaptureConfig)
    auth: AuthConfig = field(default_factory=AuthConfig)
    exclude_patterns: list[str] = field(default_factory=list)
    priority_urls: list[str] = field(default_factory=list)
    force_urls: list[str] = field(default_factory=list)
    wait_for_selectors: list[str] = field(default_factory=list)
    wait_timeout: int = 5000
    hide_selectors: list[str] = field(default_factory=list)
    remove_selectors: list[str] = field(default_factory=list)
    pre_capture_actions: list[dict] = field(default_factory=list)
    report: ReportConfig = field(default_factory=ReportConfig)
    advanced: AdvancedConfig = field(default_factory=AdvancedConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> "Config":
        """Charge la configuration depuis un fichier YAML."""
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Fichier de configuration non trouvé: {path}")

        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        return cls._from_dict(data)

    @classmethod
    def _from_dict(cls, data: dict) -> "Config":
        """Crée une configuration depuis un dictionnaire."""
        config = cls()

        # Site
        if "site" in data:
            site_data = data["site"]
            config.site = SiteConfig(
                base_url=site_data.get("base_url", config.site.base_url),
                max_pages=site_data.get("max_pages", config.site.max_pages),
                timeout=site_data.get("timeout", config.site.timeout),
            )

        # Viewports
        if "viewports" in data:
            config.viewports = {}
            for name, vp_data in data["viewports"].items():
                config.viewports[name] = ViewportConfig(
                    width=vp_data.get("width", 1920),
                    height=vp_data.get("height", 1080),
                    enabled=vp_data.get("enabled", True),
                )
        else:
            config.viewports = {
                "desktop": ViewportConfig(1920, 1080, True),
            }

        # Capture
        if "capture" in data:
            cap_data = data["capture"]
            config.capture = CaptureConfig(
                full_page=cap_data.get("full_page", config.capture.full_page),
                output_dir=cap_data.get("output_dir", config.capture.output_dir),
                format=cap_data.get("format", config.capture.format),
                quality=cap_data.get("quality", config.capture.quality),
                delay_after_load=cap_data.get("delay_after_load", config.capture.delay_after_load),
                filename_template=cap_data.get("filename_template", config.capture.filename_template),
            )

        # Auth
        if "auth" in data:
            auth_data = data["auth"]
            config.auth = AuthConfig(
                enabled=auth_data.get("enabled", config.auth.enabled),
                type=auth_data.get("type", config.auth.type),
                login_url=auth_data.get("login_url", config.auth.login_url),
                username_field=auth_data.get("username_field", config.auth.username_field),
                password_field=auth_data.get("password_field", config.auth.password_field),
                submit_selector=auth_data.get("submit_selector", config.auth.submit_selector),
                success_indicator=auth_data.get("success_indicator", config.auth.success_indicator),
                failure_indicator=auth_data.get("failure_indicator", config.auth.failure_indicator),
                username=auth_data.get("username") or os.environ.get("SCREENSHOT_USERNAME"),
                password=auth_data.get("password") or os.environ.get("SCREENSHOT_PASSWORD"),
            )

        # Listes simples
        config.exclude_patterns = data.get("exclude_patterns", config.exclude_patterns)
        config.priority_urls = data.get("priority_urls", config.priority_urls)
        config.force_urls = data.get("force_urls", config.force_urls)
        config.wait_for_selectors = data.get("wait_for_selectors", config.wait_for_selectors)
        config.wait_timeout = data.get("wait_timeout", config.wait_timeout)
        config.hide_selectors = data.get("hide_selectors", config.hide_selectors)
        config.remove_selectors = data.get("remove_selectors", config.remove_selectors)
        config.pre_capture_actions = data.get("pre_capture_actions", config.pre_capture_actions)

        # Report
        if "report" in data:
            rep_data = data["report"]
            config.report = ReportConfig(
                enabled=rep_data.get("enabled", config.report.enabled),
                output=rep_data.get("output", config.report.output),
                include_successful=rep_data.get("include_successful", config.report.include_successful),
                include_failed=rep_data.get("include_failed", config.report.include_failed),
                include_excluded=rep_data.get("include_excluded", config.report.include_excluded),
                include_timing=rep_data.get("include_timing", config.report.include_timing),
                include_file_sizes=rep_data.get("include_file_sizes", config.report.include_file_sizes),
            )

        # Advanced
        if "advanced" in data:
            adv_data = data["advanced"]
            config.advanced = AdvancedConfig(
                parallel_captures=adv_data.get("parallel_captures", config.advanced.parallel_captures),
                user_agent=adv_data.get("user_agent", config.advanced.user_agent),
                extra_headers=adv_data.get("extra_headers", config.advanced.extra_headers) or {},
                ignore_https_errors=adv_data.get("ignore_https_errors", config.advanced.ignore_https_errors),
                headless=adv_data.get("headless", config.advanced.headless),
                slow_mo=adv_data.get("slow_mo", config.advanced.slow_mo),
            )

        return config

    def get_enabled_viewports(self) -> dict[str, ViewportConfig]:
        """Retourne uniquement les viewports activés."""
        return {name: vp for name, vp in self.viewports.items() if vp.enabled}

    def save_yaml(self, path: str | Path) -> None:
        """Sauvegarde la configuration dans un fichier YAML."""
        path = Path(path)
        data = self._to_dict()

        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

    def _to_dict(self) -> dict:
        """Convertit la configuration en dictionnaire."""
        return {
            "site": {
                "base_url": self.site.base_url,
                "max_pages": self.site.max_pages,
                "timeout": self.site.timeout,
            },
            "viewports": {
                name: {"width": vp.width, "height": vp.height, "enabled": vp.enabled}
                for name, vp in self.viewports.items()
            },
            "capture": {
                "full_page": self.capture.full_page,
                "output_dir": self.capture.output_dir,
                "format": self.capture.format,
                "quality": self.capture.quality,
                "delay_after_load": self.capture.delay_after_load,
                "filename_template": self.capture.filename_template,
            },
            "auth": {
                "enabled": self.auth.enabled,
                "type": self.auth.type,
                "login_url": self.auth.login_url,
                "username_field": self.auth.username_field,
                "password_field": self.auth.password_field,
                "submit_selector": self.auth.submit_selector,
                "success_indicator": self.auth.success_indicator,
                "failure_indicator": self.auth.failure_indicator,
            },
            "exclude_patterns": self.exclude_patterns,
            "priority_urls": self.priority_urls,
            "force_urls": self.force_urls,
            "wait_for_selectors": self.wait_for_selectors,
            "wait_timeout": self.wait_timeout,
            "hide_selectors": self.hide_selectors,
            "remove_selectors": self.remove_selectors,
            "pre_capture_actions": self.pre_capture_actions,
            "report": {
                "enabled": self.report.enabled,
                "output": self.report.output,
                "include_successful": self.report.include_successful,
                "include_failed": self.report.include_failed,
                "include_excluded": self.report.include_excluded,
                "include_timing": self.report.include_timing,
                "include_file_sizes": self.report.include_file_sizes,
            },
            "advanced": {
                "parallel_captures": self.advanced.parallel_captures,
                "user_agent": self.advanced.user_agent,
                "extra_headers": self.advanced.extra_headers,
                "ignore_https_errors": self.advanced.ignore_https_errors,
                "headless": self.advanced.headless,
                "slow_mo": self.advanced.slow_mo,
            },
        }


def load_config(path: str | Path | None = None) -> Config:
    """
    Charge la configuration depuis un fichier YAML.
    Si aucun chemin n'est fourni, cherche screenshot_config.yaml dans le répertoire courant.
    """
    if path is None:
        default_paths = [
            Path("screenshot_config.yaml"),
            Path("screenshot_config.yml"),
            Path("config.yaml"),
            Path("config.yml"),
        ]
        for p in default_paths:
            if p.exists():
                path = p
                break

    if path is None:
        # Retourne une config par défaut si aucun fichier trouvé
        return Config()

    return Config.from_yaml(path)
