import streamlit as st
import pandas as pd
from datetime import date, timedelta
from supabase import create_client, Client

st.set_page_config(page_title="ValidaSaaS - Controle de Vencimentos", page_icon="🛒", layout="wide")

# --- CONEXÃO COM O SUPABASE ---
SUPABASE_URL = "https://" + "pnmerwzezszhmhzbtbts" + ".supabase.co"
SUPABASE_KEY = "sb_publishable_Ix9jjpiM-wq8dMAD_QA8uw__AH06UzE"

@st.cache_resource
def init_connection() -> Client:
    return create_client(SUPABASE_URL, SUPABASE_KEY)

try:
    supabase = init_connection()
except Exception as e:
    st.error("Erro ao conectar no Supabase. Verifique sua conexão.")
    st.stop()

st.title("🛒 ValidaSaaS — Monitoramento de Validades e Rebaixas")
st.caption("Dados sincronizados em tempo real na nuvem (Supabase)")

# --- FUNÇÕES DO BANCO DE DADOS ---
def carregar_todos_lotes():
    resposta = supabase.table("lotes_validade").select("*").order("id", desc=True).execute()
    return resposta.data

def inserir_lote(ean, produto, categoria, corredor, qtd, preco_normal, validade):
    dados = {
        "ean": ean if ean else "Sem EAN",
        "produto": produto,
        "categoria": categoria,
        "corredor": corredor if corredor else "Geral",
        "qtd": int(qtd),
        "preco_normal": float(preco_normal),
        "validade": validade.isoformat(),
        "status": "Ativo"
    }
    supabase.table("lotes_validade").insert(dados).execute()

def atualizar_status_lote(lote_id, novo_status):
    supabase.table("lotes_validade").update({"status": novo_status}).eq("id", lote_id).execute()

# --- REGRAS DE NEGÓCIO: SEMÁFORO E REBAIXA ---
def classificar_lote(dias):
    if dias < 0:
        return "⛔ VENCIDO (MULTA!)", 0.0, "Retirar da gôndola IMEDIATAMENTE"
    elif dias <= 3:
        return "🔴 Crítico (0-3 dias)", 0.50, "Queima de estoque (-50%) ou Retirada"
    elif dias <= 14:
        return "🟠 Rebaixa Urgente (4-14 dias)", 0.30, "Aplicar etiqueta amarela (-30%)"
    elif dias <= 30:
        return "🟡 Atenção (15-30 dias)", 0.15, "Destacar na ponta de gôndola (-15%)"
    else:
        return "🟢 Seguro (+30 dias)", 0.0, "Venda normal"

# --- BARRA LATERAL: ENTRADA DE NOVO LOTE ---
with st.sidebar:
    st.header("📥 Nova Entrada de Estoque")
    with st.form("form_entrada", clear_on_submit=True):
        ean = st.text_input("Código de Barras (EAN)", placeholder="Ex: 7891000100103")
        produto = st.text_input("Nome do Produto", placeholder="Ex: Queijo Mussarela 500g")
        categoria = st.selectbox("Categoria", ["Laticínios", "Açougue / Frios", "Hortifrúti", "Padaria", "Mercearia", "Bebidas", "Limpeza / Higiene"])
        corredor = st.text_input("Corredor / Gôndola", placeholder="Ex: Corredor 03")
        qtd = st.number_input("Quantidade (unidades)", min_value=1, value=10, step=1)
        preco_normal = st.number_input("Preço Normal (R$)", min_value=0.10, value=9.90, step=0.10, format="%.2f")
        validade = st.date_input("Data de Validade", min_value=date.today() - timedelta(days=30), value=date.today() + timedelta(days=15), format="DD/MM/YYYY")
        
        submitted = st.form_submit_button("✅ Registrar Lote na Nuvem", use_container_width=True)
        if submitted:
            if produto.strip() == "":
                st.error("Digite o nome do produto.")
            else:
                inserir_lote(ean, produto, categoria, corredor, qtd, preco_normal, validade)
                st.success(f"Lote de '{produto}' salvo na nuvem!")
                st.rerun()

# --- CARREGAMENTO E SEPARAÇÃO DOS DADOS ---
hoje = date.today()
todos_lotes = carregar_todos_lotes()

ativos_lista = []
historico_lista = []

for item in todos_lotes:
    data_val = date.fromisoformat(item["validade"])
    dias_restantes = (data_val - hoje).days
    nivel, desconto, acao = classificar_lote(dias_restantes)
    preco_normal = float(item["preco_normal"])
    preco_sugerido = round(preco_normal * (1 - desconto), 2)
    valor_total_normal = round(item["qtd"] * preco_normal, 2)
    valor_total_rebaixa = round(item["qtd"] * preco_sugerido, 2)

    if item["status"] == "Ativo":
        ativos_lista.append({
            "id": item["id"],
            "Status": nivel,
            "Dias": dias_restantes,
            "Validade": data_val.strftime("%d/%m/%Y"),
            "Produto": item["produto"],
            "EAN": item["ean"],
            "Categoria": item["categoria"],
            "Local": item["corredor"],
            "Qtd": item["qtd"],
            "Preço Atual": f"R$ {preco_normal:.2f}",
            "Sugestão Rebaixa": f"R$ {preco_sugerido:.2f}" if desconto > 0 else "Manter",
            "Ação Recomendada": acao,
            "Risco Total": valor_total_normal
        })
    else:
        if item["status"] == "Vendido na Promoção (Rebaixa)":
            valor_recuperado = valor_total_rebaixa if desconto > 0 else round(valor_total_normal * 0.80, 2)
            valor_perdido = 0.0
        elif item["status"] == "Esgotado (Venda Normal)":
            valor_recuperado = valor_total_normal
            valor_perdido = 0.0
        else:
            valor_recuperado = 0.0
            valor_perdido = valor_total_normal

        historico_lista.append({
            "id": item["id"],
            "Resultado / Ação": item["status"],
            "Produto": item["produto"],
            "Categoria": item["categoria"],
            "Validade": data_val.strftime("%d/%m/%Y"),
            "Qtd": item["qtd"],
            "Valor Cheio (R$)": valor_total_normal,
            "Receita Salva (R$)": valor_recuperado,
            "Perda / Quebra (R$)": valor_perdido
        })

# --- ABAS PRINCIPAIS DO SISTEMA ---
aba_gondola, aba_historico = st.tabs(["📋 Gôndola e Alertas", "📊 Histórico e Relatório de Economia"])

# ==================== ABA 1: GÔNDOLA ====================
with aba_gondola:
    df_ativos = pd.DataFrame(ativos_lista)
    
    if not df_ativos.empty:
        df_ativos = df_ativos.sort_values(by="Dias", ascending=True)
        criticos = df_ativos[df_ativos["Dias"] <= 3]
        rebaixa = df_ativos[(df_ativos["Dias"] > 3) & (df_ativos["Dias"] <= 14)]
        risco_financeiro = df_ativos[df_ativos["Dias"] <= 14]["Risco Total"].sum()

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("🔴 Críticos / Vencidos", f"{len(criticos)} lotes")
        col2.metric("🟠 Para Rebaixa (4-14d)", f"{len(rebaixa)} lotes")
        col3.metric("💰 Valor em Risco (14d)", f"R$ {risco_financeiro:,.2f}")
        col4.metric("📦 Total Lotes Ativos", f"{len(df_ativos)} lotes")

        st.divider()
        st.subheader("📋 Fila de Vencimentos (Ordenada por Urgência)")
        colunas_visiveis = ["Status", "Dias", "Validade", "Produto", "Local", "Qtd", "Preço Atual", "Sugestão Rebaixa", "Ação Recomendada"]
        st.dataframe(df_ativos[colunas_visiveis], use_container_width=True, hide_index=True)

        st.subheader("⚡ Registrar Baixa / Ação na Gôndola")
        c1, c2, c3 = st.columns([3, 2, 1])
        opcoes_lotes = {f"{row['Produto']} (Vence: {row['Validade']} | Qtd: {row['Qtd']})": row["id"] for _, row in df_ativos.iterrows()}
        
        lote_selecionado = c1.selectbox("Selecione o lote:", list(opcoes_lotes.keys()))
        motivo_baixa = c2.selectbox("Ação realizada:", [
            "Vendido na Promoção (Rebaixa)",
            "Esgotado (Venda Normal)",
            "Retirado para Descarte / Troca",
            "Vencido na Gôndola (Perda)"
        ])
        if c3.button("Confirmar Baixa", type="primary", use_container_width=True):
            id_real = opcoes_lotes[lote_selecionado]
            atualizar_status_lote(id_real, motivo_baixa)
            st.rerun()
    else:
        st.info("Nenhum lote ativo no momento. Cadastre um produto na barra lateral ou confira os itens baixados na aba 'Histórico e Relatório de Economia'.")

# ==================== ABA 2: HISTÓRICO E ECONOMIA ====================
with aba_historico:
    df_hist = pd.DataFrame(historico_lista)
    
    if not df_hist.empty:
        total_promocao = df_hist[df_hist["Resultado / Ação"] == "Vendido na Promoção (Rebaixa)"]["Receita Salva (R$)"].sum()
        total_salvo_geral = df_hist["Receita Salva (R$)"].sum()
        total_perdas = df_hist["Perda / Quebra (R$)"].sum()
        lotes_evitados_multa = len(df_hist[df_hist["Resultado / Ação"] != "Vencido na Gôndola (Perda)"])

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("🤑 Salvo em Promoções", f"R$ {total_promocao:,.2f}", help="Receita recuperada vendendo antes do vencimento")
        k2.metric("💵 Receita Total Girada", f"R$ {total_salvo_geral:,.2f}", help="Promoções + Vendas normais antes de vencer")
        k3.metric("🗑️ Perdas / Descarte", f"R$ {total_perdas:,.2f}")
        k4.metric("🛡️ Lotes Resolvidos", f"{lotes_evitados_multa} lotes")

        st.divider()
        st.subheader("📑 Registro Completo de Movimentações")
        
        filtro_acao = st.multiselect(
            "Filtrar por tipo de ação:",
            options=df_hist["Resultado / Ação"].unique(),
            default=df_hist["Resultado / Ação"].unique()
        )
        df_filtrado = df_hist[df_hist["Resultado / Ação"].isin(filtro_acao)]
        
        colunas_hist = ["Resultado / Ação", "Produto", "Categoria", "Validade", "Qtd", "Valor Cheio (R$)", "Receita Salva (R$)", "Perda / Quebra (R$)"]
        st.dataframe(df_filtrado[colunas_hist], use_container_width=True, hide_index=True)

        csv = df_filtrado[colunas_hist].to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            label="📥 Baixar Relatório em Planilha (CSV / Excel)",
            data=csv,
            file_name=f"relatorio_economia_validasaas_{hoje}.csv",
            mime="text/csv"
        )

        with st.expander("↩️ Desfazer uma baixa (devolver lote para Ativo)"):
            opcoes_estorno = {f"ID {row['id']} - {row['Produto']} ({row['Resultado / Ação']})": row["id"] for _, row in df_hist.iterrows()}
            item_estorno = st.selectbox("Escolha o registro para reativar:", list(opcoes_estorno.keys()))
            if st.button("Devolver para Gôndola"):
                atualizar_status_lote(opcoes_estorno[item_estorno], "Ativo")
                st.rerun()
    else:
        st.info("Ainda não há histórico de baixas. Assim que você confirmar a baixa de um lote na primeira aba, os resultados financeiros aparecerão aqui!")
