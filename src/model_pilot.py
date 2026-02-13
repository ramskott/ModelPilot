import streamlit as st
import ollama
import json
import os
import csv
from datetime import datetime

# --- Configuration & Paths ---
SLM = "qwen3:1.7b"
LLM = "qwen3:14b"
# Updated path logic for the new folder structure
BASE_DIR = os.path.dirname(__file__)
PROMPTS_PATH = os.path.join(BASE_DIR, 'config', 'prompts.json')
LOG_PATH = os.path.join(BASE_DIR, 'data', 'decisions_log.csv')

# Ensure the data folder exists for the log
if not os.path.exists(os.path.dirname(LOG_PATH)):
    os.makedirs(os.path.dirname(LOG_PATH))

def load_config():
    if not os.path.exists(PROMPTS_PATH):
        st.error(f"Missing {PROMPTS_PATH}!")
        st.stop()
    with open(PROMPTS_PATH, 'r') as f:
        return json.load(f)

def log_decision(prompt, decision, model_used):
    file_exists = os.path.isfile(LOG_PATH)
    with open(LOG_PATH, mode='a', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(['Timestamp', 'User Prompt', 'Decision', 'Model Used'])
        writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), prompt[:100], decision, model_used])

def get_routing_decision(user_input, config):
    messages = [{"role": "system", "content": config["router_system_prompt"]}]
    for ex in config["few_shot_examples"]:
        messages.append({"role": "user", "content": ex["user"]})
        messages.append({"role": "assistant", "content": ex["assistant"]})
    messages.append({"role": "user", "content": f"Classify this: {user_input}"})
    response = ollama.chat(model=SLM, messages=messages)
    return response['message']['content'].strip().upper()

# --- UI Setup ---
st.set_page_config(page_title="Managed AI Router", page_icon="🧠")
st.title("🧠 Managed AI Router")
config = load_config()

if "messages" not in st.session_state:
    st.session_state.messages = []
if "last_model" not in st.session_state:
    st.session_state.session_state_last_model = None

# Sidebar: Logs
with st.sidebar:
    st.header("Admin")
    if os.path.exists(LOG_PATH):
        import pandas as pd
        df = pd.read_csv(LOG_PATH)
        st.dataframe(df.tail(5), hide_index=True)
    if st.button("Clear Chat"):
        st.session_state.messages = []
        st.session_state.last_model = None
        st.rerun()

# Display Chat History
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# --- Helper: Run Generation ---
def generate_response(target_model, user_prompt):
    with st.chat_message("assistant"):
        with st.spinner(f"{target_model} is thinking..."):
            stream = ollama.chat(
                model=target_model,
                messages=st.session_state.messages,
                stream=True,
            )
            response_content = st.write_stream(chunk['message']['content'] for chunk in stream)
    st.session_state.messages.append({"role": "assistant", "content": response_content})
    st.session_state.last_model = target_model
    st.rerun()

# Handle New Input
if prompt := st.chat_input("Message the router..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Step 1: Routing
    with st.status("Triaging request...", expanded=False) as status:
        decision = get_routing_decision(prompt, config)
        target_model = LLM if "HARD" in decision else SLM
        status.update(label=f"Routing to {target_model} ({decision})", state="complete")
        log_decision(prompt, decision, target_model)

    # Step 2: Generation
    generate_response(target_model, prompt)

# --- The "Rerun with 14B" Option ---
# Only show if the last model used was the small one
if st.session_state.get("last_model") == SLM and st.session_state.messages:
    if st.button("🚀 Not deep enough? Rerun last query with 14B"):
        # Remove the last assistant message from history to "clean up"
        if st.session_state.messages[-1]["role"] == "assistant":
            st.session_state.messages.pop()
        
        # Get the last user prompt
        last_user_prompt = next(m["content"] for m in reversed(st.session_state.messages) if m["role"] == "user")
        
        log_decision(last_user_prompt, "MANUAL_OVERRIDE", LLM)
        generate_response(LLM, last_user_prompt)