# DengueInsight - Fase 1, Fase 2, Fase 2.2 e Fase 3

## Visao geral

O projeto evolui no mesmo codigo-base:

- Fase 1: ETL de dengue (CSV -> SQLite)
- Fase 2: API Flask JSON
- Fase 2.2: semantica de localizacao corrigida + tabela auxiliar de municipios IBGE
- Fase 3: dashboard web responsivo consumindo a API
- Otimizacao: cache agregado no SQLite para consultas rapidas do dashboard

Banco principal: `dengue.db`  
Tabela principal: `casos_dengue`  
Tabela auxiliar (opcional): `municipios_ibge`

## Tecnologias

- Python 3.10+
- pandas
- Flask
- HTML5
- Bootstrap 5
- JavaScript puro
- Chart.js
- SQLite

## Estrutura

```text
project/
├── data/
│   ├── raw/
│   ├── processed/
│   └── reference/
│       └── municipios_ibge.csv
├── scripts/
│   └── create_indexes.py
├── src/
│   ├── api/
│   │   ├── __init__.py
│   │   ├── app.py
│   │   ├── routes.py
│   │   └── services.py
│   ├── db/
│   │   ├── __init__.py
│   │   ├── connection.py
│   │   └── indexes.py
│   ├── etl/
│   │   ├── __init__.py
│   │   ├── extract.py
│   │   ├── load.py
│   │   ├── reference_load.py
│   │   └── transform.py
│   └── config.py
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       └── dashboard.js
├── templates/
│   └── index.html
├── main.py
├── run_api.py
├── dengue.db
├── requirements.txt
└── README.md
```

## Instalacao

No diretorio `project/`:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Fase 2.2 - tabela auxiliar de municipios

Crie (ou confirme) a pasta `data/reference/` e adicione `municipios_ibge.csv`.

Colunas obrigatorias:

- `codigo_municipio`
- `nome_municipio`
- `uf_codigo`
- `uf_sigla`

Coluna opcional:

- `regiao`

Exemplo:

```csv
codigo_municipio,nome_municipio,uf_codigo,uf_sigla,regiao
530010,Brasilia,53,DF,Centro-Oeste
431490,Porto Alegre,43,RS,Sul
355030,Sao Paulo,35,SP,Sudeste
```

Se o arquivo nao existir, o pipeline nao quebra e segue sem a tabela auxiliar.

## Executar pipeline (ETL + referencia + indices)

```bash
python project/main.py
```

`python project/main.py` faz automaticamente:

1. Processa CSVs da dengue em chunks
2. Recria/carrega `casos_dengue`
3. Corrige derivacoes (`idade_anos_aprox`, codigos de notificacao, obito, hospitalizado)
4. Carrega `municipios_ibge` se o CSV existir
5. Cria indices automaticamente com `CREATE INDEX IF NOT EXISTS`
6. Recria tabelas agregadas de cache do dashboard:
   - `dashboard_resumo`
   - `dashboard_casos_por_uf`
   - `dashboard_casos_por_municipio`
   - `dashboard_casos_por_mes`
   - `dashboard_distribuicao_sexo`
   - `dashboard_distribuicao_classificacao`
   - `dashboard_filtros_anos`
   - `dashboard_filtros_ufs`
   - `dashboard_filtros_municipios`

`scripts/create_indexes.py` permanece apenas como utilitario opcional.

Observacao: se o banco estiver aberto por outro processo (API em execucao, viewer SQLite, IDE), o refresh pode falhar com `database is locked`. Feche os processos e execute `python main.py` novamente.
Observacao de performance: a primeira geracao das tabelas de cache pode demorar alguns minutos (milhoes de registros), mas depois disso o carregamento do dashboard fica significativamente mais rapido.

## Semantica de localizacao (API + dashboard)

- UF principal: `uf_codigo_notificacao` (derivada de `SG_UF_NOT`)
- Municipio principal: `municipio_codigo_notificacao` (derivada de `ID_MUNICIP`)

A API exibe labels amigaveis (sigla/nome) quando a tabela auxiliar estiver disponivel.

## Executar API + Dashboard

```bash
python project/run_api.py
```

Acesse no navegador:

- `http://127.0.0.1:5055/` (Dashboard)
- `http://127.0.0.1:5055/api/health` (health check)

## Execucao amigavel (Launcher desktop)

Para usuario comum (a partir da raiz `DengueInsight/`), rode:

```bash
python main.py
```

Alternativamente, dentro de `project/`:

```bash
python launcher.py
```

O launcher oferece:

- botao `Preparar dados` (executa `main.py`)
- botao `Iniciar Dashboard` (executa `run_api.py` em segundo plano)
- abertura automatica do navegador
- botao para encerrar API
- area de logs/status em tempo real

Se `dengue.db` ja existir, o launcher pergunta se deseja recriar os dados ou apenas iniciar o dashboard.

## Modos de execucao (resumo)

- Usuario comum: `python main.py` (na raiz) -> abre launcher
- ETL direto (dev): `python project/main.py`
- API direta (dev): `python project/run_api.py`
- Launcher direto (dev): `python project/launcher.py`

## Endpoints utilizados no dashboard

- `GET /api/resumo`
- `GET /api/casos-por-uf`
- `GET /api/casos-por-municipio`
- `GET /api/casos-por-mes`
- `GET /api/distribuicao-sexo`
- `GET /api/distribuicao-classificacao`
- `GET /api/casos`
- `GET /api/filtros`

Os endpoints acima usam cache agregado (`dashboard_*`) de forma preferencial e fazem fallback para `casos_dengue` quando necessario.

## Filtros suportados

- `ano`
- `uf` (codigo ou sigla, ex.: `43` ou `RS`)
- `municipio` (preferencialmente codigo IBGE, ex.: `431490`)
- `sexo`
- `classificacao`

Exemplos:

```text
/api/filtros?ano=2025
/api/filtros?ano=2025&uf=43
/api/filtros?ano=2025&uf=RS
/api/filtros?ano=2025&uf=43&include_municipios=true&municipios_limit=100
```

## Tratamento de erros

- `400` para parametro invalido
- `500` para erro interno/consulta

Exemplo:

```json
{
  "error": "Parametro 'page' invalido"
}
```

## Gerar executavel (.exe)

Consulte [build_exe.md](/Users/josem/PycharmProjects/DengueInsight/project/build_exe.md) para o passo a passo com PyInstaller.
