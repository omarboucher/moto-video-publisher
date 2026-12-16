from __future__ import annotations

from pathlib import Path

from motosempre_publisher.errors import PublisherError, redact
from motosempre_publisher.paths import SCOPES, resolve_client_secrets, write_private_file


def _credentials_class():
    from google.oauth2.credentials import Credentials

    return Credentials


def load_credentials(token_path: Path, client_secrets: Path):
    """Carrega o token local ou abre o navegador na primeira vez.

    O token só é gravado em disco. Não é impresso.
    """
    Credentials = _credentials_class()
    creds = None
    if token_path.is_file():
        creds = Credentials.from_authorized_user_file(str(token_path), list(SCOPES))
        granted = set(getattr(creds, "scopes", None) or [])
        if granted and not set(SCOPES).issubset(granted):
            creds = None
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        from google.auth.transport.requests import Request

        from motosempre_publisher.tls_groups import hybrid_requests_session

        try:
            creds.refresh(Request(hybrid_requests_session()))
        except Exception as exc:
            message = redact(str(exc))
            raise PublisherError(
                "Não foi possível renovar o login. "
                f"Apague o arquivo de token e rode auth de novo. Detalhe: {message}"
            ) from exc
        write_private_file(token_path, creds.to_json())
        return creds

    if not client_secrets.is_file():
        raise PublisherError(
            "client_secret.json não encontrado. Baixe o cliente OAuth do tipo "
            "App para computador no Google Cloud e salve o JSON em "
            f"{client_secrets} ou passe --client-secrets. "
            "O passo a passo está no README."
        )
    from google_auth_oauthlib.flow import InstalledAppFlow

    from motosempre_publisher.tls_groups import prepare_requests_session

    print(
        "Abrindo o navegador para autorizar o canal. "
        "Entre com a conta Google dona do canal configurado em expected_handle. "
        "Se a Google avisar que o app não foi verificado, isso é esperado enquanto "
        "o projeto está em teste: Avançado, depois acessar o app, e aceitar os dois escopos."
    )
    try:
        flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets), list(SCOPES))
        prepare_requests_session(flow.oauth2session)
        creds = flow.run_local_server(port=0, open_browser=True, prompt="consent")
    except Exception as exc:
        message = redact(str(exc))
        raise PublisherError(
            "A autorização falhou. Confira se o cliente OAuth é do tipo Desktop, "
            "se o seu Gmail está na lista de usuários de teste e se a YouTube Data API v3 "
            f"está ativada. Detalhe: {message}"
        ) from exc
    write_private_file(token_path, creds.to_json())
    print(f"Login salvo em {token_path}. O conteúdo desse arquivo não é mostrado aqui.")
    return creds


def build_youtube(creds):
    from googleapiclient.discovery import build

    from motosempre_publisher.tls_groups import install_httplib2_hybrid_group

    install_httplib2_hybrid_group()
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def open_youtube(token_path: Path, client_secrets: Path):
    creds = load_credentials(token_path, client_secrets)
    return build_youtube(creds)


def client_secrets_for(explicit: str | None) -> Path:
    return resolve_client_secrets(explicit)
