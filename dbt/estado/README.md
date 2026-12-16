# Estado de referência do dbt (slim CI, ADR 0029)

O `manifest.json` desta pasta é uma **fotografia do projeto dbt como ele é em produção**. Ele existe
para uma pergunta só, que é a primeira de quem revisa um PR: **o que esta mudança mexe?**

Com ele, o CI responde sozinho, em `.github/workflows/ci.yml`:

```bash
dbt ls --quiet --select state:modified --state estado --target prod --output name
```

`state:modified` compara o projeto do PR com esta fotografia e devolve os nós diferentes: o model que
mudou e, de quebra, os testes que dependem dele. O resultado aparece no resumo do job, ao lado do PR.

## O que ele NÃO é

- **Não é o resultado de uma execução.** Ele sai de `dbt parse`, que lê os arquivos e não conecta em
  banco nenhum. Por isso o slim CI custa zero e não precisa de credencial.
- **Não prova que o SQL roda.** Para isso seria preciso construir as tabelas no Athena, que é
  varredura paga a cada PR. Está recusado por enquanto, com o motivo escrito no ADR 0029.
- **Não tem segredo.** Conferido em 15/12/2026: nenhum ID de conta, nenhum nome de perfil da AWS,
  nenhum nome de bucket. Só definição de model, hash e configuração.

## Como atualizar, e quando

**Quando:** no mesmo PR que muda model, teste, seed ou macro. É aí que alguém está olhando para essa
parte do projeto, e é a única hora em que atualizar não é trabalho extra.

**Como**, da raiz do repositório:

```bash
cd dbt
uv run --frozen dbt parse --target prod
cp target/manifest.json estado/manifest.json
```

Não precisa de sessão SSO: `--target prod` aqui escolhe os nomes de schema (`silver`, `gold`), não a
conexão.

**O risco de não atualizar:** o arquivo envelhece calado. O CI continua verde e passa a responder
sobre um passado, dizendo que um model mudou quando ele só está diferente desta foto antiga. Estado
velho não quebra nada; ele mente baixinho, e é por isso que esta instrução está escrita aqui dentro,
e não só no ADR.
