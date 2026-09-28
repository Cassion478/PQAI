import streamlit as st
import time

from ui.components.auth import render_auth

def render_personal_tab(client):
    if not st.session_state.get('token'):
        render_auth(client)
        return

    st.title("📁 Personal Documents")
    st.markdown("Upload your own PDFs and ask questions about them. These documents are kept entirely separate from the scientific global corpus.")

    # Initialize session state for collections
    if "personal_collections" not in st.session_state:
        st.session_state.personal_collections = []
    if "active_collection_id" not in st.session_state:
        st.session_state.active_collection_id = None
    if "personal_chat_history" not in st.session_state:
        st.session_state.personal_chat_history = {} # collection_id -> list of messages


    def handle_api_error(e):
        if hasattr(e, 'status_code') and e.status_code == 401:
            st.warning("Session expired. Please log in again.")
            st.session_state.token = None
            st.session_state.personal_collections = []
            st.session_state.active_collection_id = None
            st.session_state.personal_chat_history = {}
            time.sleep(1)
            st.rerun()
        else:
            st.error(f"Error: {e}")

    # Function to refresh collections
    def refresh_collections():
        try:
            cols = client.list_personal_collections()
            st.session_state.personal_collections = cols
        except Exception as e:
            handle_api_error(e)


    # Initial load
    if not st.session_state.personal_collections:
        refresh_collections()

    # Sidebar / Top area: Collection Management
    with st.expander("📁 Manage Collections", expanded=not st.session_state.active_collection_id):
        col1, col2 = st.columns([1, 1])
        
        with col1:
            st.subheader("Select Collection")
            if st.session_state.personal_collections:
                options = {c["id"]: c["name"] for c in st.session_state.personal_collections}
                selected_id = st.selectbox(
                    "Active Collection",
                    options=list(options.keys()),
                    format_func=lambda x: options[x],
                    index=list(options.keys()).index(st.session_state.active_collection_id) if st.session_state.active_collection_id in options else 0
                )
                if selected_id != st.session_state.active_collection_id:
                    st.session_state.active_collection_id = selected_id
                    st.rerun()
            else:
                st.info("No collections found. Create one first.")

        with col2:
            st.subheader("Create Collection")
            new_name = st.text_input("Collection Name", placeholder="e.g. Project Specs")
            if st.button("Create", use_container_width=True) and new_name:
                try:
                    res = client.create_personal_collection(new_name)
                    st.success(f"Created collection: {res['name']}")
                    st.session_state.active_collection_id = res['id']
                    refresh_collections()
                    st.rerun()
                except Exception as e:
                    st.error(f"Failed to create: {e}")

    if not st.session_state.active_collection_id:
        st.warning("Please select or create a collection to proceed.")
        return

    st.divider()

    col_docs, col_chat = st.columns([1, 2])

    with col_docs:
        if "upload_success" in st.session_state:
            res = st.session_state.upload_success
            st.success(f"✅ **Upload accepted. Processing started.**\n\n`{res['filename']}`")
            del st.session_state.upload_success

        st.subheader("📑 Documents in this collection")
        
                # List Documents
        has_processing = False
        try:
            docs = client.list_personal_documents(st.session_state.active_collection_id)
            if docs:
                st.caption(f"Available documents: {len(docs)}")
                for d in docs:
                    status = d.get('status', 'READY')
                    if status == 'READY':
                        st.markdown(f"- 📄 `{d['filename']}` **[Ready]**")
                    elif status == 'PROCESSING':
                        st.markdown(f"- ⏳ `{d['filename']}` **[Processing]**")
                        has_processing = True
                    elif status == 'FAILED':
                        st.markdown(f"- ❌ `{d['filename']}` **[Failed - retry upload]**")
            else:
                st.info("No documents in this collection.")
        except Exception as e:
            st.error(f"Error fetching documents: {e}")

        if has_processing:
            if st.button("Refresh Status", type="primary"):
                st.rerun()
            import time
            time.sleep(3)
            st.rerun()
        else:
            if st.button("Refresh Status"):
                st.rerun()

        st.markdown("---")
        
        # Upload
        uploaded_file = st.file_uploader("Upload PDF", type=["pdf"])
        if uploaded_file:
            if st.button("Upload to Collection", use_container_width=True):
                with st.spinner("Uploading and processing..."):
                    try:
                        bytes_data = uploaded_file.read()
                        res = client.upload_personal_document(st.session_state.active_collection_id, bytes_data, uploaded_file.name)
                        st.session_state.upload_success = res
                        st.rerun()
                    except Exception as e:
                        if hasattr(e, 'status_code') and e.status_code == 409:
                            st.warning("⚠️ **This document is already uploaded in this collection.**\n\nYou can ask questions about the existing document below.")
                        else:
                            st.error(f"Upload failed: {e}")

    with col_chat:
        st.subheader("💬 Ask questions about your documents")
        
        cid = st.session_state.active_collection_id
        if cid not in st.session_state.personal_chat_history:
            st.session_state.personal_chat_history[cid] = []
            
        history = st.session_state.personal_chat_history[cid]
        
        # Display history
        for msg in history:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                if "sources" in msg and msg["sources"]:
                    with st.expander("Sources & Validation"):
                        st.markdown(f"**Validation Status**: `{msg.get('validation_status', 'UNKNOWN')}`")
                        for s in msg["sources"]:
                            st.markdown(f"- **{s.get('filename', 'Unknown')}** (Pages: {', '.join(map(str, s.get('pages', [])))})")
                            st.caption(f"Chunk: {s.get('chunk_id')}")
        
        # Chat input
        query = st.chat_input("Ask about your documents...")
        if query:
            # Append user msg
            history.append({"role": "user", "content": query})
            with st.chat_message("user"):
                st.markdown(query)
            
            with st.chat_message("assistant"):
                with st.spinner("Searching and answering..."):
                    try:
                        res = client.ask_personal(cid, query)
                        ans = res.get("answer", "")
                        validation = res.get("validation", {}).get("status", "UNKNOWN")
                        sources = res.get("sources", [])
                        
                        st.markdown(ans)
                        
                        if sources:
                            with st.expander("Sources & Validation"):
                                st.markdown(f"**Validation Status**: `{validation}`")
                                for s in sources:
                                    st.markdown(f"- **{s.get('filename', 'Unknown')}** (Pages: {', '.join(map(str, s.get('pages', [])))})")
                                    st.caption(f"Chunk: {s.get('chunk_id')}")
                        
                        history.append({
                            "role": "assistant", 
                            "content": ans,
                            "sources": sources,
                            "validation_status": validation
                        })
                    except Exception as e:
                        st.error(f"Failed to get answer: {e}")
                        history.append({"role": "assistant", "content": f"Error: {e}"})
