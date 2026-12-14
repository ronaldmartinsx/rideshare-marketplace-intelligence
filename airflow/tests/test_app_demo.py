"""Guardas do modo demonstração do app (Fase 6, ADR 0026, 09/12/2026).

O QUE ESTE MODO PROMETE, E O QUE PRECISA SER COBRADO
A versão pública do app mostra quatro respostas GRAVADAS de uma execução real, e não chama a AWS
nem a API. Duas promessas, e cada uma pode ser quebrada de um jeito que não falha:

  1. "não chama nada": basta alguém importar o `_comum` no topo do arquivo, ou acrescentar boto3 ao
     `requirements.txt` do deploy, e o servidor público passa a ter como falar com a nuvem. Nada
     quebra; só deixa de ser verdade o que a faixa diz;
  2. "gravadas de uma execução real": o formato tem de guardar o que PROVA isso (o SQL executado, o
     custo, os bytes varridos). Um arquivo sem esses campos vira texto escrito por alguém com a
     cara de resposta do agente, que é registro fabricado.

A ausência de boto3 e de anthropic no `requirements.txt` é a trava de verdade do deploy: não é uma
regra pedindo para não chamar, é não existir biblioteca para chamar.

TESTE DE CONTRATO: precisa de `app/` e da raiz, que o `astro dev pytest` não copia. Roda no Mac
pelo `scripts/testar.sh`, igual ao `test_app_tema.py`.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
CAMINHO_APP = RAIZ / "app" / "agente_streamlit.py"
CAMINHO_DEMO = RAIZ / "app" / "demo.py"
CAMINHO_REQUISITOS = RAIZ / "requirements.txt"

precisa_do_repo = pytest.mark.skipif(
    not CAMINHO_DEMO.is_file(),
    reason="teste de CONTRATO: precisa de app/, que fica fora de airflow/ — rode no Mac.",
)

PROIBIDOS_NO_DEPLOY = ("boto3", "anthropic", "botocore")


def _arvore(caminho: Path) -> ast.Module:
    return ast.parse(caminho.read_text(encoding="utf-8"))


def _importes_do_topo(arvore: ast.Module) -> set[str]:
    nomes: set[str] = set()
    for no in arvore.body:  # só o topo: import dentro de função é tardio, e é o que se quer
        if isinstance(no, ast.Import):
            nomes.update(a.name.split(".")[0] for a in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module:
            nomes.add(no.module.split(".")[0])
    return nomes


# ---------------------------------------------------------------------------
# 1. O servidor público não tem como falar com a nuvem
# ---------------------------------------------------------------------------


@precisa_do_repo
def test_o_requirements_do_deploy_nao_tem_boto3_nem_anthropic():
    """A trava do deploy é uma AUSÊNCIA, e por isso tem de ser testada: ausência não grita."""
    linhas = [
        linha.split("#")[0].strip().lower()
        for linha in CAMINHO_REQUISITOS.read_text(encoding="utf-8").splitlines()
    ]
    pacotes = [linha for linha in linhas if linha]

    for proibido in PROIBIDOS_NO_DEPLOY:
        assert not any(p.startswith(proibido) for p in pacotes), (
            f"{proibido} entrou no requirements.txt do deploy público. Com ele instalado, o "
            "servidor passa a ter como chamar a nuvem, e a faixa de demonstração vira mentira."
        )
    assert any(p.startswith("streamlit==") for p in pacotes), "o deploy precisa do streamlit pinado"


@precisa_do_repo
def test_o_config_versionado_sobe_em_servidor_sem_teclado():
    """Regressão do primeiro deploy, derrubado em 10/12/2026 por uma linha de conveniência.

    `headless = false` manda o Streamlit abrir o navegador E perguntar o e-mail na primeira
    execução. No Mac isso é conveniência; no servidor do Streamlit Cloud não há ninguém para
    apertar Enter, e o processo fica esperando a resposta: a porta 8501 nunca abre e o health check
    morre com "connection refused". O log mostra o "Welcome to Streamlit!" colado no erro.

    O padrão VERSIONADO tem de ser o que funciona em qualquer máquina, inclusive a sem teclado. A
    conveniência local é passada na linha de comando pelo `scripts/subir_app.sh`.
    """
    config = (RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    linhas = [
        linha.split("#")[0].strip()
        for linha in config.splitlines()
        if linha.split("#")[0].strip().startswith("headless")
    ]
    assert linhas == ["headless = true"], (
        f"o .streamlit/config.toml versionado tem {linhas}. Com `headless = false` o deploy "
        "público trava no prompt de e-mail do Streamlit e nunca abre a porta."
    )

    subir = (RAIZ / "scripts" / "subir_app.sh").read_text(encoding="utf-8")
    # Só as linhas que EXECUTAM: a contagem no arquivo inteiro casava também com o comentário que
    # explica a opção, e o teste reprovava um script correto. Mesmo erro das duas guardas que
    # casavam com a própria docstring.
    executam = [
        linha for linha in subir.splitlines()
        if "streamlit run" in linha and not linha.strip().startswith("#")
    ]
    assert len(executam) == 2, f"o subir_app.sh tem {len(executam)} linhas que sobem o app"
    assert all("--server.headless=false" in linha for linha in executam), (
        "o subir_app.sh deixou de abrir o navegador em um dos modos (vivo e demonstração)"
    )


@precisa_do_repo
def test_o_app_nao_importa_o_comum_no_topo():
    """`_comum` é a porta da AWS e da API. No topo, ele é importado mesmo em modo demonstração.

    Ele continua existindo para o app vivo, importado DENTRO das funções que precisam dele. Isto
    aqui cobra só o lugar: topo não.
    """
    assert "_comum" not in _importes_do_topo(_arvore(CAMINHO_APP)), (
        "o app voltou a importar `_comum` no topo: no modo demonstração isso carrega o caminho "
        "da nuvem numa página pública."
    )


@precisa_do_repo
def test_o_app_poe_o_airflow_no_caminho_antes_de_importar_o_demo():
    """Regressão do defeito de 09/12/2026: `ModuleNotFoundError: No module named 'include'`.

    Até o modo demonstração existir, `airflow/` entrava no `sys.path` como EFEITO COLATERAL do
    `import _comum`, que fazia a inserção lá dentro. Tirar o `_comum` do topo (ele é a porta da AWS
    e da API, e não pode ser carregado na versão pública) quebrou o `import demo`, que precisa de
    `include.llm`. O defeito aparece longe da causa: o rastro acusa `app/demo.py`, e o erro está na
    ordem dos imports de outro arquivo.

    Quem depende de um caminho declara o caminho. O teste cobra as duas coisas: que a inserção do
    `airflow/` exista, e que ela venha ANTES do import que depende dela.
    """
    arvore = _arvore(CAMINHO_APP)

    insercoes = [
        no.lineno for no in ast.walk(arvore)
        if isinstance(no, ast.Call) and "sys.path.insert" in ast.unparse(no.func)
        and "airflow" in ast.unparse(no)
    ]
    assert insercoes, "o app não põe `airflow/` no sys.path: ele depende de alguém fazer isso"

    importa_demo = [
        no.lineno for no in arvore.body
        if isinstance(no, ast.Import) and any(a.name == "demo" for a in no.names)
    ]
    assert importa_demo, "o app deixou de importar o módulo das respostas gravadas"
    assert min(insercoes) < min(importa_demo), (
        "o `sys.path.insert` do airflow/ vem DEPOIS do `import demo`, que precisa de include.llm"
    )


@precisa_do_repo
def test_a_tela_de_demonstracao_nao_alcanca_a_nuvem():
    """A função da versão pública não pode CHAMAR `_comum`, `preparar` nem cliente nenhum.

    O teste olha os IDENTIFICADORES da árvore, não o texto do código: a primeira versão procurava
    as palavras e casava com a própria docstring da função, que lista justamente o que ela não
    pode ter. Pela árvore, a pergunta é "ela usa isso?" em vez de "a palavra aparece?".
    """
    (funcao,) = [
        no for no in ast.walk(_arvore(CAMINHO_APP))
        if isinstance(no, ast.FunctionDef) and no.name == "_tela_de_demonstracao"
    ]
    usados = {no.id for no in ast.walk(funcao) if isinstance(no, ast.Name)}
    usados |= {no.attr for no in ast.walk(funcao) if isinstance(no, ast.Attribute)}
    for no in ast.walk(funcao):
        if isinstance(no, ast.Import):
            usados |= {a.name.split(".")[0] for a in no.names}
        elif isinstance(no, ast.ImportFrom) and no.module:
            usados.add(no.module.split(".")[0])

    proibidos = {"_comum", "preparar", "cliente_da_api", "autorizar", "boto3", "anthropic"}
    achados = sorted(usados & proibidos)
    assert not achados, (
        f"a tela de demonstração usa {achados}. Ela não pode ter caminho até a nuvem."
    )


@precisa_do_repo
def test_o_modulo_das_respostas_gravadas_e_puro():
    """`app/demo.py` lê e escreve JSON. Nada de rede mora nele."""
    importes = _importes_do_topo(_arvore(CAMINHO_DEMO))
    for proibido in PROIBIDOS_NO_DEPLOY + ("_comum", "requests"):
        assert proibido not in importes, f"app/demo.py importou {proibido}"


@precisa_do_repo
def test_o_modo_e_explicito_e_o_padrao_e_o_app_vivo():
    """Deduzir o modo da falta de credencial serviria resposta gravada como se fosse nova.

    A sessão SSO expira todo dia. Se a ausência dela ligasse o modo demonstração, um dia o app da
    máquina do dono passaria a mostrar respostas gravadas com cara de respostas novas, sem nada
    falhar. O modo tem de ser dito por quem publica.
    """
    (funcao,) = [
        no for no in ast.walk(_arvore(CAMINHO_APP))
        if isinstance(no, ast.FunctionDef) and no.name == "modo_configurado"
    ]
    corpo = ast.unparse(funcao)
    assert "RIDESHARE_APP_MODO" in corpo, "o nome da variável do modo mudou"
    assert "os.environ.get" in corpo, "o modo deixou de ler a variável de ambiente"
    assert "st.secrets" in corpo, (
        "o modo deixou de ler o st.secrets, que é a porta que o Streamlit Community Cloud oferece"
    )
    # O padrão é o app vivo nas DUAS portas: nenhuma delas pode ligar a demonstração sozinha.
    # `ast.unparse` reescreve aspas duplas como simples, então a busca é pela forma normalizada.
    assert corpo.count("'vivo'") >= 2, "o padrão vivo sumiu de um dos dois caminhos"


# ---------------------------------------------------------------------------
# 2. O formato guarda o que prova que a execução aconteceu
# ---------------------------------------------------------------------------


def _resposta_de_mentira(demo_mod, agente, athena):
    """Uma resposta INVENTADA, só para o teste de ida e volta do formato.

    Ela nunca vai para `app/demo/respostas.json`: o arquivo publicado é escrito pelo
    `perguntar.py --gravar`, com o que o agente respondeu de verdade. Aqui é `tmp_path`.
    """
    return agente.Resposta(
        pergunta="Quantas corridas saíram do JFK em setembro de 2026?",
        situacao="ok",
        texto="Em setembro de 2026 saíram 1.234.567 corridas do JFK.",
        sql="SELECT 1",
        tentativas_de_sql=1,
        resultado=athena.Resultado(
            colunas=("corridas",),
            linhas=(("1234567",),),
            bytes_varridos=12 * 1024 * 1024,
            milissegundos=2500,
            id_execucao="execucao-de-teste",
        ),
        gasto=agente.Gasto(entrada=10, escrita_cache=20, leitura_cache=30, saida=40, chamadas=2),
    )


@precisa_do_repo
def test_ida_e_volta_preserva_o_que_a_tela_mostra(tmp_path: Path):
    """O que a tela desenha tem de sobreviver ao JSON: texto, SQL, linhas, MB, custo e tentativas.

    Se um campo se perder aqui, o painel "Como esta resposta foi produzida" aparece pela metade na
    página pública, e a promessa de que são os números daquela execução deixa de ser verificável.
    """
    sys.path.insert(0, str(RAIZ / "app"))
    sys.path.insert(0, str(RAIZ / "airflow"))
    import demo as demo_mod
    from include.llm import agente, athena

    original = _resposta_de_mentira(demo_mod, agente, athena)
    caminho = tmp_path / "respostas.json"
    demo_mod.gravar([original], caminho)

    gravado_em, lidas = demo_mod.carregar(caminho)

    assert gravado_em
    (volta,) = lidas.values()
    assert volta.texto == original.texto
    assert volta.sql == original.sql
    assert volta.situacao == original.situacao
    assert volta.tentativas_de_sql == original.tentativas_de_sql
    assert volta.gasto == original.gasto
    assert volta.gasto.dolares == original.gasto.dolares
    assert volta.resultado is not None
    assert len(volta.resultado) == len(original.resultado)
    assert volta.resultado.megabytes_varridos == original.resultado.megabytes_varridos
    assert volta.resultado.colunas == original.resultado.colunas


@precisa_do_repo
def test_o_identificador_da_execucao_nao_e_publicado(tmp_path: Path):
    """Ele é identificador interno de uma conta, e não acrescenta nada a quem lê a demonstração."""
    sys.path.insert(0, str(RAIZ / "app"))
    sys.path.insert(0, str(RAIZ / "airflow"))
    import demo as demo_mod
    from include.llm import agente, athena

    caminho = tmp_path / "respostas.json"
    demo_mod.gravar([_resposta_de_mentira(demo_mod, agente, athena)], caminho)

    assert "execucao-de-teste" not in caminho.read_text(encoding="utf-8")
    _, lidas = demo_mod.carregar(caminho)
    (volta,) = lidas.values()
    assert volta.resultado is not None and volta.resultado.id_execucao == ""


@precisa_do_repo
def test_formato_de_outra_versao_para_em_vez_de_adivinhar(tmp_path: Path):
    """Arquivo velho com campo faltando viraria tela pública pela metade, sem erro nenhum."""
    sys.path.insert(0, str(RAIZ / "app"))
    sys.path.insert(0, str(RAIZ / "airflow"))
    import demo as demo_mod

    caminho = tmp_path / "respostas.json"
    caminho.write_text('{"versao": 0, "gravado_em": "2026-12-09", "respostas": []}', encoding="utf-8")

    with pytest.raises(ValueError, match="versão"):
        demo_mod.carregar(caminho)


@precisa_do_repo
def test_sem_arquivo_a_falha_diz_como_gravar(tmp_path: Path):
    sys.path.insert(0, str(RAIZ / "app"))
    sys.path.insert(0, str(RAIZ / "airflow"))
    import demo as demo_mod

    with pytest.raises(FileNotFoundError, match="--gravar"):
        demo_mod.carregar(tmp_path / "nao-existe.json")

# ---------------------------------------------------------------------------
# 3. O que a tela pública promete depois da revisão de 13/12/2026
# ---------------------------------------------------------------------------


def _funcao(arvore: ast.Module, nome: str) -> ast.FunctionDef:
    (funcao,) = [
        no for no in ast.walk(arvore)
        if isinstance(no, ast.FunctionDef) and no.name == nome
    ]
    return funcao


def _chamadas(no: ast.AST) -> list[str]:
    """Os nomes chamados dentro de um pedaço de árvore, como `componentes.rodape`."""
    return [
        ast.unparse(chamada.func)
        for chamada in ast.walk(no)
        if isinstance(chamada, ast.Call)
    ]


@precisa_do_repo
def test_nenhum_elemento_desativado_na_tela():
    """Widget desativado promete uma ação que a página não tem.

    O modo demonstração tinha um `st.chat_input(disabled=True)` com o motivo escrito DENTRO do
    campo, que é o lugar onde ninguém lê: a pessoa clica, nada acontece, e a explicação está no
    texto cinza de dentro. No lugar dele ficou uma linha dizendo onde a pergunta livre existe de
    verdade (rodar localmente).

    O `disabled=estourou` do modo vivo CONTINUA valendo, e por isso o teste procura só a constante
    `True`: lá o campo é desligado por um fato (o teto da sessão estourou), e a frase ao lado
    explica. Aqui era desligado para sempre.
    """
    arvore = _arvore(CAMINHO_APP)
    fixos = [
        ast.unparse(chamada)
        for chamada in ast.walk(arvore)
        if isinstance(chamada, ast.Call)
        for palavra in chamada.keywords
        if palavra.arg == "disabled"
        and isinstance(palavra.value, ast.Constant)
        and palavra.value.value is True
    ]
    assert not fixos, (
        f"voltou um elemento desativado para sempre na tela: {fixos}. Desativado é promessa que a "
        "página não cumpre; uma linha com o caminho real não promete nada."
    )


@precisa_do_repo
def test_o_aviso_de_demonstracao_aparece_uma_vez_so():
    """Dois avisos dizendo a mesma coisa é o jeito mais rápido de alguém parar de ler os dois."""
    arvore = _arvore(CAMINHO_APP)
    avisos = [c for c in _chamadas(arvore) if c.endswith("aviso_de_demonstracao")]
    assert len(avisos) == 1, f"o aviso de demonstração aparece {len(avisos)} vezes no app"


@precisa_do_repo
def test_a_demonstracao_mostra_uma_resposta_por_vez():
    """Clicar num cartão SUBSTITUI a resposta anterior, em vez de empilhar como conversa.

    POR QUE ISSO É GARANTIA E NÃO GOSTO. Empilhar respostas gravadas tem dois defeitos: a página
    cresce para baixo até a ação principal sair da tela, e clicar duas vezes no mesmo cartão mostra
    a mesma resposta duas vezes, como se o agente tivesse sido perguntado de novo. Ele não foi:
    nada é consultado nesta página.

    O teste cobra a FORMA de desenhar uma só (sem laço sobre histórico) e a ausência do botão de
    limpar, que só faz sentido onde existe conversa para limpar.
    """
    tela = _funcao(_arvore(CAMINHO_APP), "_tela_de_demonstracao")

    lacos = [no for no in ast.walk(tela) if isinstance(no, (ast.For, ast.While))]
    assert not lacos, (
        "a tela de demonstração voltou a desenhar um histórico em laço. Ali é uma resposta por "
        "vez: a escolha mora em session_state['demo_escolhida'], e o clique troca o valor."
    )

    chamadas = _chamadas(tela)
    assert not [c for c in chamadas if c.endswith("botao_limpar")], (
        "o botão de limpar voltou ao modo demonstração, onde não há conversa para limpar"
    )
    assert any(c.endswith("cartoes_de_pergunta") for c in chamadas)
    assert any(c.endswith("linha_para_rodar_local") for c in chamadas)
