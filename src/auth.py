"""
Gestion de l'authentification pour l'outil de capture.
"""

import getpass
from typing import Optional

from playwright.async_api import Page, BrowserContext
from rich.console import Console
from rich.prompt import Prompt

from .config import Config, AuthConfig


console = Console()


class AuthenticationError(Exception):
    """Erreur d'authentification."""
    pass


async def authenticate(
    page: Page,
    config: Config,
    username: Optional[str] = None,
    password: Optional[str] = None,
) -> bool:
    """
    Effectue l'authentification sur le site.

    Args:
        page: Page Playwright
        config: Configuration de l'application
        username: Nom d'utilisateur (optionnel, demandé si non fourni)
        password: Mot de passe (optionnel, demandé si non fourni)

    Returns:
        True si l'authentification a réussi

    Raises:
        AuthenticationError: Si l'authentification échoue
    """
    auth_config = config.auth

    if not auth_config.enabled:
        return True

    # Récupération des credentials
    username = username or auth_config.username
    password = password or auth_config.password

    if not username:
        username = Prompt.ask("[bold cyan]Nom d'utilisateur[/]")

    if not password:
        password = getpass.getpass("Mot de passe: ")

    if auth_config.type == "form":
        return await _authenticate_form(page, config, username, password)
    elif auth_config.type == "basic":
        return await _authenticate_basic(page, config, username, password)
    elif auth_config.type == "token":
        return await _authenticate_token(page, config, username, password)
    else:
        raise AuthenticationError(f"Type d'authentification non supporté: {auth_config.type}")


async def _authenticate_form(
    page: Page,
    config: Config,
    username: str,
    password: str,
) -> bool:
    """Authentification via formulaire web."""
    auth_config = config.auth
    base_url = config.site.base_url.rstrip("/")
    login_url = f"{base_url}{auth_config.login_url}"

    console.print(f"[dim]Navigation vers {login_url}...[/]")

    try:
        await page.goto(login_url, wait_until="networkidle")
    except Exception as e:
        raise AuthenticationError(f"Impossible d'accéder à la page de login: {e}")

    # Remplissage du formulaire
    try:
        # Essayer par name, puis par id
        username_selector = f"[name='{auth_config.username_field}'], #{auth_config.username_field}"
        password_selector = f"[name='{auth_config.password_field}'], #{auth_config.password_field}"

        await page.fill(username_selector, username)
        await page.fill(password_selector, password)

        # Soumission
        await page.click(auth_config.submit_selector)

        # Attendre la navigation
        await page.wait_for_load_state("networkidle")

    except Exception as e:
        raise AuthenticationError(f"Erreur lors du remplissage du formulaire: {e}")

    # Vérification du succès
    return await _verify_auth_success(page, auth_config)


async def _authenticate_basic(
    page: Page,
    config: Config,
    username: str,
    password: str,
) -> bool:
    """Authentification HTTP Basic."""
    context = page.context

    # Configurer les credentials HTTP Basic
    await context.set_extra_http_headers({
        "Authorization": f"Basic {_encode_basic_auth(username, password)}"
    })

    # Tester l'accès
    base_url = config.site.base_url.rstrip("/")
    try:
        response = await page.goto(base_url, wait_until="networkidle")
        if response and response.status == 401:
            raise AuthenticationError("Échec de l'authentification Basic (401)")
        return True
    except Exception as e:
        raise AuthenticationError(f"Erreur d'authentification Basic: {e}")


async def _authenticate_token(
    page: Page,
    config: Config,
    username: str,
    password: str,
) -> bool:
    """
    Authentification par token.
    Le 'username' est utilisé comme token dans ce cas.
    """
    context = page.context

    # Ajouter le token en header
    await context.set_extra_http_headers({
        "Authorization": f"Bearer {username}"
    })

    # Tester l'accès
    base_url = config.site.base_url.rstrip("/")
    try:
        response = await page.goto(base_url, wait_until="networkidle")
        if response and response.status == 401:
            raise AuthenticationError("Échec de l'authentification par token (401)")
        return True
    except Exception as e:
        raise AuthenticationError(f"Erreur d'authentification token: {e}")


async def _verify_auth_success(page: Page, auth_config: AuthConfig) -> bool:
    """Vérifie si l'authentification a réussi."""
    # Vérifier l'indicateur d'échec
    if auth_config.failure_indicator:
        try:
            failure_elem = await page.query_selector(auth_config.failure_indicator)
            if failure_elem:
                raise AuthenticationError("Échec de l'authentification (indicateur d'erreur détecté)")
        except Exception:
            pass

    # Vérifier l'indicateur de succès
    if auth_config.success_indicator:
        try:
            success_elem = await page.wait_for_selector(
                auth_config.success_indicator,
                timeout=5000
            )
            if success_elem:
                return True
        except Exception:
            raise AuthenticationError(
                f"Échec de l'authentification (indicateur de succès '{auth_config.success_indicator}' non trouvé)"
            )

    return True


def _encode_basic_auth(username: str, password: str) -> str:
    """Encode les credentials en Base64 pour HTTP Basic Auth."""
    import base64
    credentials = f"{username}:{password}"
    return base64.b64encode(credentials.encode()).decode()


async def check_auth_required(page: Page, config: Config) -> bool:
    """
    Vérifie si une authentification est nécessaire.

    Navigue vers la page d'accueil et vérifie si on est redirigé vers le login.
    """
    if not config.auth.enabled:
        return False

    base_url = config.site.base_url.rstrip("/")

    try:
        response = await page.goto(base_url, wait_until="networkidle")
        current_url = page.url

        # Vérifier si on a été redirigé vers la page de login
        if config.auth.login_url in current_url:
            return True

        # Vérifier le code de réponse
        if response and response.status == 401:
            return True

        # Vérifier si l'indicateur de succès n'est pas présent
        if config.auth.success_indicator:
            success_elem = await page.query_selector(config.auth.success_indicator)
            if not success_elem:
                return True

        return False

    except Exception:
        return True


class CredentialManager:
    """Gestionnaire de credentials avec support keyring optionnel."""

    SERVICE_NAME = "screenshot-capture-tool"

    def __init__(self):
        self._keyring_available = self._check_keyring()

    def _check_keyring(self) -> bool:
        """Vérifie si keyring est disponible."""
        try:
            import keyring
            return True
        except ImportError:
            return False

    def save_credentials(self, username: str, password: str) -> bool:
        """
        Sauvegarde les credentials de manière sécurisée.

        Returns:
            True si sauvegardé avec keyring, False sinon
        """
        if self._keyring_available:
            try:
                import keyring
                keyring.set_password(self.SERVICE_NAME, "username", username)
                keyring.set_password(self.SERVICE_NAME, "password", password)
                return True
            except Exception:
                pass
        return False

    def load_credentials(self) -> tuple[Optional[str], Optional[str]]:
        """
        Charge les credentials sauvegardés.

        Returns:
            Tuple (username, password) ou (None, None)
        """
        if self._keyring_available:
            try:
                import keyring
                username = keyring.get_password(self.SERVICE_NAME, "username")
                password = keyring.get_password(self.SERVICE_NAME, "password")
                return username, password
            except Exception:
                pass
        return None, None

    def delete_credentials(self) -> bool:
        """Supprime les credentials sauvegardés."""
        if self._keyring_available:
            try:
                import keyring
                keyring.delete_password(self.SERVICE_NAME, "username")
                keyring.delete_password(self.SERVICE_NAME, "password")
                return True
            except Exception:
                pass
        return False
