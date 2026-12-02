import os
import uuid

import httpx
import streamlit as st


API_BASE_URL = os.getenv("AGENTFORGE_API_URL", "http://localhost:8000").rstrip("/")


st.set_page_config(page_title="AgentForge AI", page_icon="A", layout="wide")


st.title("AgentForge AI")
st.caption("Customer support and refund approval console")

customer_tab, approver_tab = st.tabs(["Customer support", "Refund approval"])

with customer_tab:
    customer_token = st.text_input(
        "Customer bearer token",
        type="password",
        key="customer_token",
    )
    message = st.text_area("Your question", max_chars=5000)
    order_id = st.text_input("Order ID", placeholder="ORD-1001")

    if st.button("Send", type="primary"):
        if not customer_token:
            st.error("Enter a customer bearer token.")
        elif len(message.strip()) < 5:
            st.error("Enter a question of at least five characters.")
        else:
            try:
                response = httpx.post(
                    f"{API_BASE_URL}/api/v1/support/messages",
                    headers={"Authorization": f"Bearer {customer_token}"},
                    json={
                        "message": message.strip(),
                        "order_id": order_id.strip() or None,
                    },
                    timeout=35.0,
                )
                if response.is_success:
                    payload = response.json()
                    st.write(payload["message"])
                    st.info(f"Status: {payload['status']}")
                    if payload.get("thread_id"):
                        st.session_state.approval_thread_id = payload["thread_id"]
                        st.code(payload["thread_id"], language="text")
                else:
                    st.error(response.json().get("detail", response.text))
            except httpx.RequestError as error:
                st.error(f"Could not reach AgentForge API: {error}")

with approver_tab:
    approver_token = st.text_input(
        "Refund approver bearer token",
        type="password",
        key="approver_token",
    )
    thread_id = st.text_input(
        "Approval thread ID",
        value=st.session_state.get("approval_thread_id", ""),
    )
    decision = st.radio("Decision", ["Approve", "Reject"], horizontal=True)

    if st.button("Submit decision"):
        try:
            parsed_thread_id = str(uuid.UUID(thread_id.strip()))
        except (ValueError, AttributeError):
            st.error("Enter a valid approval thread ID.")
        else:
            if not approver_token:
                st.error("Enter an approver bearer token.")
            else:
                try:
                    response = httpx.post(
                        f"{API_BASE_URL}/api/v1/support/refunds/{parsed_thread_id}/approval",
                        headers={"Authorization": f"Bearer {approver_token}"},
                        json={"approved": decision == "Approve"},
                        timeout=35.0,
                    )
                    if response.is_success:
                        payload = response.json()
                        st.write(payload["message"])
                        st.info(f"Status: {payload['status']}")
                    else:
                        st.error(response.json().get("detail", response.text))
                except httpx.RequestError as error:
                    st.error(f"Could not reach AgentForge API: {error}")
