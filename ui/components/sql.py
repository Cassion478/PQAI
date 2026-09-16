import pandas as pd
import streamlit as st
from ui.api_client import PQAIClient, APIClientError

def render_sql_tab(client: PQAIClient):
    """
    Renders the NL-to-SQL database metadata query interface.
    Display generated SQL as read-only. Does not assume specific table structures.
    """
    st.header("📊 Database Metadata (NL-to-SQL)")
    st.markdown(
        "Ask statistical or metadata questions in natural language. The system translates "
        "your request into read-only SQL executed through the Phase 13 security boundary."
    )

    with st.form("sql_form"):
        query = st.text_input(
            "Metadata Question",
            placeholder="e.g. How many papers were published in each category?",
            key="sql_query_input"
        )
        submitted = st.form_submit_button("Run Database Query", type="primary")

    if submitted:
        if not query.strip():
            st.warning("Please enter a question.")
            return

        with st.status("📊 Translating natural language to SQL...", expanded=True) as status:
            try:
                response = client.nl2sql(query=query.strip())
                status.update(label="Query executed successfully", state="complete", expanded=False)
            except APIClientError as e:
                st.error(f"SQL Query Error: {e.detail}", icon="🚨")
                status.update(label="Query failed", state="error", expanded=False)
                return

        generated_sql = response.get("generated_sql", "")
        cols = response.get("columns", [])
        rows = response.get("rows", [])
        row_count = response.get("row_count", len(rows))
        exec_time = response.get("execution_time_ms", 0.0)

        # Read-only SQL View (User Correction #3)
        st.subheader("Generated SQL (read-only)")
        st.code(generated_sql, language="sql")

        st.caption(f"Execution Latency: `{exec_time:.1f} ms` | Returned `{row_count}` rows")

        if rows and cols:
            df = pd.DataFrame(rows, columns=cols)
            st.subheader("Query Results")
            st.dataframe(df, use_container_width=True)
        else:
            st.info("No rows returned from query execution. Try rephrasing your question.", icon="ℹ️")
