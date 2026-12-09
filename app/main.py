import importlib.util
import sys

from fastapi import FastAPI
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from app.core.paths import ROOT_DIR, STATIC_DIR

from app.routers import colaboradores, emails, empresas, historico, rescisoes, ui

try:  # ponte para rodar o app Flask (WSGI) dentro do FastAPI
    from a2wsgi import WSGIMiddleware
except ImportError:  # sem o a2wsgi instalado, usa a versão do próprio Starlette
    from starlette.middleware.wsgi import WSGIMiddleware


app = FastAPI(title="Gerenciamento de Funcionários")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

app.include_router(empresas.router)
app.include_router(colaboradores.router)
app.include_router(historico.router)
app.include_router(emails.router)


@app.get("/", tags=["Sistema"])
def inicio():
    return RedirectResponse(url="/painel")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)
app.include_router(rescisoes.router)
app.include_router(ui.router)


# ---------------------------------------------------------------------------
# Conferência de recibos (pasta conferencia-recibos, app Flask)
# Fica disponível em /conferencia/ e aparece no menu "Recibos" do painel.
# ---------------------------------------------------------------------------
PREFIXO_RECIBOS = "/conferencia"


def _carregar_conferencia_recibos():
    pasta = ROOT_DIR / "conferencia-recibos"
    if str(pasta) not in sys.path:
        sys.path.append(str(pasta))  # para os imports internos (calculos, db, modelo_recibo)
    spec = importlib.util.spec_from_file_location("conferencia_recibos_app", pasta / "app.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo.app


def _com_prefixo(wsgi_app, prefixo):
    """Faz o Flask saber que está em /conferencia (links e arquivos estáticos)."""
    def wrapper(environ, start_response):
        caminho = environ.get("PATH_INFO", "")
        if caminho.startswith(prefixo):
            environ["PATH_INFO"] = caminho[len(prefixo):] or "/"
        environ["SCRIPT_NAME"] = prefixo
        return wsgi_app(environ, start_response)
    return wrapper


app.mount(
    PREFIXO_RECIBOS,
    WSGIMiddleware(_com_prefixo(_carregar_conferencia_recibos(), PREFIXO_RECIBOS)),
    name="conferencia-recibos",
)
