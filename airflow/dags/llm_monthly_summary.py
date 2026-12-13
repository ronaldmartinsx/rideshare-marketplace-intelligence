"""DAG llm_monthly_summary: os deltas do mês em SQL, a narrativa pelo modelo (Fase 6, spec 9.3 "b").

    escolher_mes ──> medir ──> narrar ──> publicar

A REGRA INVIOLÁVEL DESTA DAG: o modelo nunca calcula número.

`medir` roda duas consultas fixas e revisadas, que calculam tudo (totais, variação mês a mês,
variação ano a ano, take rate em pontos percentuais, zonas que subiram e que caíram) e devolvem cada
número JÁ EM TEXTO. `narrar` manda esses dois CSV ao modelo, que só escreve. `publicar` confere, um
por um, que todo número do texto existe na entrada, e só então grava o Markdown no S3.

Ponte com o que você conhece: é a divisão entre a medida DAX e o rótulo do visual. A medida calcula,
o rótulo mostra. Um rótulo que faz conta própria um dia mostra número que não existe em lugar nenhum.

POR QUE CADA PASSO É UMA TASK SEPARADA
Diferente da `ml_forecast`, aqui nada é pesado: os dois CSV têm algumas centenas de bytes e passam
pelo XCom à vontade. Então a divisão é por TIPO DE RISCO, e cada fronteira é um lugar de olhar:

| task | o que pode dar errado | custo de repetir |
|---|---|---|
| `escolher_mes` | mês fora do formato, ou mês sem dado na Gold | nada |
| `medir` | consulta errada, recorte vazio | só a varredura do Athena |
| `narrar` | o modelo calcular, inventar número ou trocar pp por % | uma chamada paga |
| `publicar` | nada: ela só grava o que já passou na conferência | nada |

Com `narrar` isolada, o retry de uma falha de rede não refaz a varredura, e uma reprovação na
conferência aparece na task certa, com o número reprovado no log.

GATILHO: o Asset `gold_previsao`, publicado pela `ml_forecast` ("Após ml_forecast", Seção 7 da
spec). O resumo NÃO usa a previsão: ele fala do realizado. A dependência serve para as duas DAGs
pagas não rodarem ao mesmo tempo e para o resumo sair depois que o mês inteiro foi processado. O
preço dessa escolha está registrado: se a `ml_forecast` falhar, o resumo não sai, mesmo tendo todo o
dado de que precisa.

O QUE ESTA DAG CUSTA, MEDIDO EM 13/12/2026 (antes era estimativa, e ela estava baixa):
duas consultas ao Athena no recorte de três meses, e uma chamada ao modelo (duas se a conferência
reprovar a primeira). A primeira execução de verdade custou **$0,03437** na chamada, com 1.352
tokens de saída.

A estimativa anterior dizia "menos de $0,02 por rodada" e errou pela MESMA razão da estimativa de
06/12/2026: contar a entrada e subestimar a saída. Aqui a saída não é só a narrativa de 130 palavras;
ela inclui a deliberação do modelo, e deliberação é `output_tokens`, a ponta cara. O número acima é
medição, não conta de guardanapo: ele saiu do XCom da task `narrar`.

A varredura do Athena desta DAG continua NÃO MEDIDA: ela não registra bytes varridos, e o que se
sabe é o teto do desenho (três partições de uma tabela de fato).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from airflow.sdk import Param, dag, task

from include.ingestao.assets import GOLD_PREVISAO

log = logging.getLogger(__name__)


@dag(
    dag_id="llm_monthly_summary",
    schedule=[GOLD_PREVISAO],  # dependência por DADO, não por horário (spec, Seção 7)
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,  # duas rodadas ao mesmo tempo gravariam o mesmo arquivo e pagariam duas vezes
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=2),
    },
    params={
        "ambiente": Param("prod", enum=["dev", "prod"]),
        "mes": Param(
            "",
            type="string",
            description="Mês AAAA-MM. Vazio = o mês mais recente da Gold.",
        ),
        "gastar": Param(
            True,
            type="boolean",
            description="False: mede e mostra os CSV, sem chamar o modelo e sem publicar.",
        ),
    },
    tags=["llm", "resumo", "fase-6"],
    doc_md=__doc__,
)
def llm_monthly_summary():

    @task
    def escolher_mes(**contexto) -> dict:
        """Qual mês o resumo descreve, e quais são os dois de comparação.

        O padrão é o mês mais recente da Gold, lido da tabela: `max(source_month)` numa tabela
        particionada é consulta de metadado, barata. Escrever o mês à mão no agendamento seria um
        número que envelhece calado, que é o defeito que esta fase achou três vezes.
        """
        from include.llm import config, resumo
        from include.ml import dados

        p = contexto["params"]
        pedido = (p.get("mes") or "").strip()
        banco = config.BANCO[p["ambiente"]]

        if pedido:
            mes = resumo.validar_mes(pedido)
        else:
            achado = dados.consultar(
                f"select max(source_month) as mes from {banco}.fct_demanda_zona_hora",
                p["ambiente"],
                dados.sessao_airflow(),
            )
            if achado.empty or achado["mes"].isna().all():
                from airflow.sdk.exceptions import AirflowFailException

                raise AirflowFailException(
                    f"{banco}.fct_demanda_zona_hora não tem nenhum mês: sem dado não há resumo."
                )
            mes = resumo.validar_mes(str(achado["mes"].iloc[0]))

        ref, anterior, ano_passado = resumo.meses_do_recorte(mes)
        log.info("resumo de %s; comparações: %s (mês anterior) e %s (ano passado)",
                 ref, anterior, ano_passado)
        return {"mes": ref, "mes_anterior": anterior, "mes_ano_passado": ano_passado}

    @task
    def medir(plano: dict, **contexto) -> dict:
        """As duas consultas. O ÚNICO lugar desta DAG onde se calcula.

        Devolve os CSV como texto, do jeito que vão para o modelo e do jeito que a conferência vai
        usar como verdade. É de propósito que não exista um segundo caminho: o número que o modelo
        lê e o número contra o qual ele é conferido têm de ser o MESMO texto, produzido uma vez.
        """
        from include.llm import resumo
        from include.ml import dados

        p = contexto["params"]
        mes = plano["mes"]
        sessao = dados.sessao_airflow()

        sql_totais = resumo.sql_totais(mes, p["ambiente"])
        sql_zonas = resumo.sql_zonas(mes, p["ambiente"])

        totais = dados.consultar(sql_totais, p["ambiente"], sessao)
        zonas = dados.consultar(sql_zonas, p["ambiente"], sessao)

        if totais.empty:
            from airflow.sdk.exceptions import AirflowFailException

            raise AirflowFailException(
                f"a consulta dos totais de {mes} voltou vazia. Mês sem dado na Gold não rende "
                "resumo, e um resumo sobre o vazio é pior que nenhum."
            )

        # `to_csv` sobre colunas que já são TEXTO (todo número sai do SQL com cast as varchar):
        # pandas não tem o que reformatar, então o CSV é exatamente o que o SQL produziu.
        csv_totais = totais.to_csv(index=False)
        csv_zonas = zonas.to_csv(index=False)

        for linha in totais.itertuples():
            log.info(
                "%s: %s no mês, %s no anterior (%s %s), %s no ano passado",
                linha.metrica, linha.valor_mes, linha.valor_mes_anterior,
                linha.variacao_mes_anterior, linha.unidade_da_variacao, linha.valor_ano_passado,
            )
        log.info("%d zonas no ranking", len(zonas))

        return {
            "mes": mes,
            "csv_totais": csv_totais,
            "csv_zonas": csv_zonas,
            "sql_totais": sql_totais,
            "sql_zonas": sql_zonas,
        }

    @task
    def narrar(medido: dict, **contexto) -> dict:
        """A única task que gasta com o modelo. Escreve, confere, e tem UMA segunda chance.

        A conferência roda aqui, e não só na publicação, porque é aqui que a correção é possível:
        reprovar na task seguinte obrigaria a repetir a chamada paga por causa de um retry.
        """
        from include.llm import agente, config, resumo

        p = contexto["params"]
        if not p["gastar"]:
            log.warning("gastar=False: nada foi chamado. Os CSV estão no XCom da task `medir`.")
            return {"gastou": False}

        # A origem da autorização é a execução da DAG: numa rodada agendada não há ninguém no
        # teclado, e o que importa é ficar escrito QUAL rodada gastou.
        execucao = str(contexto["run_id"])  # mesma chave que a tlc_ingest e a weather_ingest usam
        cliente = resumo.cliente_da_api(f"execução {execucao} da DAG llm_monthly_summary")

        mensagens = resumo.pedir_narrativa(
            medido["mes"], medido["csv_totais"], medido["csv_zonas"]
        )
        gasto = agente.Gasto()
        narrativa = ""
        conferencia = None

        for tentativa in range(1, config.TETO_DE_CHAMADAS_DO_RESUMO + 1):
            resposta = cliente.messages.create(
                model=config.MODELO,
                max_tokens=config.MAX_TOKENS,
                output_config={"effort": config.ESFORCO},
                system=resumo.sistema(),
                messages=mensagens,
            )
            if getattr(resposta, "stop_reason", None) in ("max_tokens", "refusal"):
                raise agente.RespostaInutilizavel(
                    f"a chamada parou por {resposta.stop_reason!r}: o texto está cortado ou "
                    "recusado, e publicar metade de um resumo é pior que não publicar."
                )

            gasto = gasto + agente.gasto_de(resposta.usage)
            narrativa = "\n".join(
                b.text for b in resposta.content if getattr(b, "type", None) == "text"
            ).strip()
            conferencia = resumo.conferir(narrativa, medido["csv_totais"], medido["csv_zonas"])

            log.info(
                "tentativa %d: %d números citados, %d reprovados (custo acumulado $%.5f)",
                tentativa, len(conferencia.citados), len(conferencia.reprovados), gasto.dolares,
            )
            if conferencia.ok:
                break

            log.warning(
                "números que não existem na entrada: %s", ", ".join(conferencia.reprovados)
            )
            if tentativa == config.TETO_DE_CHAMADAS_DO_RESUMO:
                break
            mensagens = resumo.pedir_correcao(
                medido["mes"], medido["csv_totais"], medido["csv_zonas"],
                narrativa, conferencia.reprovados,
            )

        if conferencia is None or not conferencia.ok:
            from airflow.sdk.exceptions import AirflowFailException

            reprovados = ", ".join(conferencia.reprovados) if conferencia else "?"
            raise AirflowFailException(
                f"a narrativa foi reprovada nas {config.TETO_DE_CHAMADAS_DO_RESUMO} tentativas: "
                f"{reprovados} não existem na entrada. Nada foi publicado, de propósito. O texto "
                f"recusado está no log acima, e a instrução precisa de conserto, não o número."
            )

        return {
            "gastou": True,
            "execucao": execucao,
            "narrativa": narrativa,
            "citados": list(conferencia.citados),
            "chamadas": gasto.chamadas,
            "dolares": round(gasto.dolares, 5),
            "tokens_saida": gasto.saida,
        }

    @task
    def publicar(medido: dict, narrado: dict, **contexto) -> dict:
        """Monta o Markdown e grava no S3. Não publica nada que não tenha passado na conferência.

        A trava não é este `if`: é o `resumo.documento()`, que levanta se receber uma conferência
        reprovada. Função que se recusa a existir com dado inválido dentro não dá para esquecer de
        chamar, e foi assim que o `athena.executar` (que exige um `Veredito`) e o `cliente_da_api()`
        (que exige autorização) foram desenhados nesta fase.
        """
        from include.llm import resumo
        from include.ml import dados

        if not narrado.get("gastou"):
            log.warning("gastar=False: nada a publicar.")
            return {"publicado": False}

        # A conferência roda DE NOVO aqui, sobre os textos que esta task tem na mão, e NÃO é
        # reconstruída a partir do que a task anterior disse que deu. A primeira versão deste
        # arquivo montava `Conferencia(citados=..., reprovados=())`, ou seja, afirmava "passou" por
        # decreto: a trava do `documento()` ficava decorativa, porque o único jeito de ela disparar
        # era alguém escrever um reprovado à mão. Conferir custa zero (é função pura, sem API e sem
        # AWS) e transforma a trava em verificação de verdade. É o mesmo defeito que a fase achou
        # três vezes: a trava que não pode falhar não protege nada.
        conferencia = resumo.conferir(
            narrado["narrativa"], medido["csv_totais"], medido["csv_zonas"]
        )
        if len(conferencia.citados) != len(narrado["citados"]):
            log.warning(
                "a conferência da publicação viu %d números e a da narração viu %d: "
                "os textos divergiram entre as tasks",
                len(conferencia.citados), len(narrado["citados"]),
            )

        texto = resumo.documento(
            mes=medido["mes"],
            narrativa=narrado["narrativa"],
            conferencia=conferencia,
            csv_totais=medido["csv_totais"],
            csv_zonas=medido["csv_zonas"],
            sql_dos_totais=medido["sql_totais"],
            sql_das_zonas=medido["sql_zonas"],
            gerado_em=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            execucao=narrado["execucao"],
            chamadas=narrado["chamadas"],
            dolares=narrado["dolares"],
        )

        caminho = resumo.caminho_s3(medido["mes"])
        bucket, chave = caminho.removeprefix("s3://").split("/", 1)
        dados.sessao_airflow().client("s3").put_object(
            Bucket=bucket,
            Key=chave,
            Body=texto.encode("utf-8"),
            ContentType="text/markdown; charset=utf-8",
        )

        log.info("resumo de %s publicado em %s (%d bytes)", medido["mes"], caminho, len(texto))
        log.info("narrativa:\n%s", narrado["narrativa"])
        return {
            "publicado": True,
            "caminho": caminho,
            "bytes": len(texto),
            "numeros_citados": len(narrado["citados"]),
            "dolares": narrado["dolares"],
        }

    medido = medir(escolher_mes())
    publicar(medido, narrar(medido))


llm_monthly_summary()
