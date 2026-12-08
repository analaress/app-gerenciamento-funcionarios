# Conferência de recibos

Sistema web para conferir recibos de pagamento de salário antes do envio ao colaborador.
Cada recibo passa por quatro etapas, e tudo fica registrado no histórico com o nome do responsável:

1. **Pendente** – recibo criado com os dados do cadastro (salário, dependentes, vale-transporte). Dá para corrigir os valores.
2. **Em conferência** – o responsável revisa os dados e marca “Conferi todos os dados deste recibo”.
3. **Gerado** – o PDF é gerado no modelo clássico de recibo e fica disponível para download.
4. **Enviado** – o envio é registrado (e-mail, WhatsApp, impresso ou portal). Se o envio falhar, o recibo fica **Com erro** até um novo envio dar certo.

O recibo (na tela e no PDF) segue o modelo tradicional de planilha: dados do empregador, código/nome/CBO/função do
funcionário, tabela Cód./Descrição/Referência/Vencimentos/Descontos, mensagens, totais, líquido a receber, bases de
cálculo (INSS, FGTS, IRRF), FGTS do mês, faixa do IRRF e a faixa lateral de declaração e assinatura.

## Cálculos

Feitos no servidor (`calculos.py`), com as tabelas de 2026:

- **INSS** progressivo por faixa (teto de R$ 8.475,55).
- **IRRF** com dedução por dependente (R$ 189,59), desconto simplificado (R$ 607,20) quando for mais vantajoso,
  e a redução da Lei 15.270/2025 (isenção até R$ 5.000 e redução gradual até R$ 7.350).
- **FGTS** de 8% sobre o bruto (informativo).

Os campos “INSS informado” e “IRRF informado” permitem substituir o valor calculado quando a folha usar outro valor.
Quando sair uma tabela nova, basta atualizar as constantes no topo de `calculos.py`.

## Como rodar

Requer Python 3.10 ou superior.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
python app.py
```

Abra <http://127.0.0.1:5000>. Na primeira execução é criado o banco `recibos.db` com duas empresas e quatro
colaboradores de exemplo. Empresas e colaboradores são cadastrados em **Cadastros** (link no topo da tela).

Para usar outro arquivo de banco: `RECIBOS_DB=/caminho/recibos.db python app.py`.

## Testes

```bash
pip install pytest
python -m pytest
```

## Estrutura

```
app.py              rotas Flask (páginas e API JSON)
calculos.py         INSS, IRRF e FGTS
modelo_recibo.py    layout do recibo -> SVG (tela) e PDF (ReportLab)
db.py               SQLite: tabelas e dados de exemplo
templates/          index.html (conferência) e cadastros.html
static/             app.js e style.css
tests/              testes de cálculo e do fluxo completo
```

## Publicar no GitHub

```bash
git init
git add .
git commit -m "Sistema de conferência de recibos"
git branch -M main
git remote add origin https://github.com/SEU_USUARIO/conferencia-recibos.git
git push -u origin main
```

O arquivo `recibos.db` está no `.gitignore` para que dados reais de colaboradores não sejam enviados ao repositório.
