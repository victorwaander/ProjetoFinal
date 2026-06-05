# Build do executavel do launcher (Windows)

## 1) Instalar PyInstaller

No diretorio `project/` com seu ambiente virtual ativo:

```bash
pip install pyinstaller
```

## 2) Gerar o executavel

Comando solicitado:

```bash
pyinstaller --onefile --windowed launcher.py --name DengueInsight
```

## 3) Onde fica o `.exe`

Depois do build:

- executavel: `project/dist/DengueInsight.exe`
- arquivos de build intermediarios: `project/build/`

## 4) Como distribuir

Mesmo em `--onefile`, o executavel precisa estar junto da estrutura do projeto para executar ETL/API:

- `main.py`
- `run_api.py`
- pasta `src/`
- pasta `data/` (`raw/`, `processed/`, `reference/`)
- pasta `templates/`
- pasta `static/`
- CSVs de entrada (quando for preparar dados)
- `dengue.db` (se quiser distribuir com base ja pronta)

Sugestao pratica de distribuicao:

1. criar uma pasta final (ex.: `DengueInsight_App/`)
2. copiar `DengueInsight.exe` para essa pasta
3. copiar os itens listados acima para a mesma pasta-base

## 5) Observacoes importantes

- Se usar `DengueInsight.exe` em maquina sem Python no `PATH`, os subprocessos `main.py`/`run_api.py` podem nao iniciar.
- Para reduzir risco, mantenha Python instalado na maquina alvo ou empacote com instalador que inclua runtime.
- A primeira preparacao de dados pode demorar (milhoes de registros), mas o cache agregado acelera o dashboard depois.
