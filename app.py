import io
import json
import os
import re
import urllib.request
from ddgs import DDGS
from google import genai
from google.genai import types
from gtts import gTTS
import streamlit as st

API_KEY = os.environ.get("GEMINI_API_KEY", "")
HF_TOKEN = os.environ.get("HF_TOKEN", "")
ADMIN_PASS = "1234"
client = genai.Client(api_key=API_KEY)

st.set_page_config(page_title="Jarvis AI", page_icon="🤖", layout="wide")

if "chats" not in st.session_state:
    st.session_state.chats = {"Chat 1": []}
if "current_chat" not in st.session_state:
    st.session_state.current_chat = "Chat 1"
if "admin_rules" not in st.session_state:
    st.session_state.admin_rules = []
if "audio_key" not in st.session_state:
    st.session_state.audio_key = 0

def generate_voice(text):
    clean = re.sub(r"```[\s\S]*?```", " Here is the code. ", text)
    clean = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", clean)
    clean = re.sub(r"https?:\(//\S+\)", "link", clean)
    clean = re.sub(r"[*#_`]", "", clean).strip()
    if not clean:
        return None
    tts = gTTS(text=clean, lang="en", tld="co.uk")
    fp = io.BytesIO()
    tts.write_to_fp(fp)
    fp.seek(0)
    return fp

def get_image_prompt(text):
    low = text.lower().strip()
    triggers = [
        "draw ", "draw a ", "draw an ",
        "generate a photo of ", "generate an image of ",
        "make a picture of ", "make a photo of ",
        "create an image of ", "create a photo of "
    ]
    for t in triggers:
        if low.startswith(t):
            return text[len(t):].strip()
    return None

def fetch_hf_image(prompt):
    url = "https://huggingface.co"
    headers = {
        "Authorization": f"Bearer {HF_TOKEN}",
        "Content-Type": "application/json",
    }
    data = json.dumps({"inputs": prompt}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=45) as response:
        return response.read()

with st.sidebar:
    st.title("🤖 Jarvis")
    voice_enabled = st.toggle("🔊 Voice Replies", value=True)

    if st.button("➕ New Chat", use_container_width=True):
        new_name = f"Chat {len(st.session_state.chats) + 1}"
        st.session_state.chats[new_name] = []
        st.session_state.current_chat = new_name
        st.rerun()

    st.subheader("Your Chats")
    for chat_name in list(st.session_state.chats.keys()):
        col1, col2 = st.columns([4, 1])
        if col1.button(
            chat_name, key=f"sel_{chat_name}", use_container_width=True
        ):
            st.session_state.current_chat = chat_name
            st.rerun()
        if col2.button("✕", key=f"del_{chat_name}") and len(
            st.session_state.chats
        ) > 1:
            del st.session_state.chats[chat_name]
            st.session_state.current_chat = list(st.session_state.chats.keys())[
                0
            ]
            st.rerun()

    st.divider()
    with st.expander("🔒 Admin Controls"):
        pw = st.text_input("Passcode", type="password")
        if pw == ADMIN_PASS:
            new_rule = st.text_input("Add permanent rule")
            if st.button("Save Rule") and new_rule:
                st.session_state.admin_rules.append(new_rule)
            for r in st.session_state.admin_rules:
                st.caption(f"• {r}")
            if st.button("Wipe Rules"):
                st.session_state.admin_rules = []
                st.rerun()

messages = st.session_state.chats[st.session_state.current_chat]

for msg in messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if "image" in msg:
            st.image(msg["image"])

with st.expander("📎 Attach File or 🎤 Voice Input"):
    uploaded_file = st.file_uploader(
        "Upload an image, PDF, or text file",
        type=["png", "jpg", "jpeg", "txt", "pdf"],
    )
    audio_val = st.audio_input(
        "Record a voice message", key=f"mic_{st.session_state.audio_key}"
    )

prompt = st.chat_input("Message Jarvis (or say 'draw a futuristic city')...")

if audio_val and not prompt:
    prompt = "🎤 [Voice Message]"

if prompt:
    if len(messages) == 0 and st.session_state.current_chat.startswith("Chat "):
        short_title = prompt[:22] + ("..." if len(prompt) > 22 else "")
        st.session_state.chats[short_title] = st.session_state.chats.pop(
            st.session_state.current_chat
        )
        st.session_state.current_chat = short_title
        messages = st.session_state.chats[short_title]

    messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        img_prompt = get_image_prompt(prompt) if not uploaded_file else None

        # --- HUGGING FACE FLUX.1 IMAGE GENERATION ---
        if img_prompt:
            with st.spinner("Generating image with FLUX.1..."):
                try:
                    img_bytes = fetch_hf_image(img_prompt)
                    reply = f"Here is your image of **{img_prompt}**:"
                    st.markdown(reply)
                    st.image(img_bytes)
                    messages.append(
                        {"role": "assistant", "content": reply, "image": img_bytes}
                    )

                    if voice_enabled:
                        audio_fp = generate_voice("Here is your image.")
                        if audio_fp:
                            st.audio(audio_fp, format="audio/mp3", autoplay=True)
                except Exception as e:
                    err = f"⚠️ Image Error: {e}"
                    st.markdown(err)
                    messages.append({"role": "assistant", "content": err})

        # --- NORMAL CHAT + LIVE WEB SEARCH ---
        else:
            with st.spinner("Searching the live web..."):
                web_context = ""
                if prompt != "🎤 [Voice Message]":
                    try:
                        results = DDGS().text(prompt, max_results=4)
                        if results:
                            web_context = "\n".join(
                                [
                                    f"- [{r['title']}]({r['href']}): {r['body']}"
                                    for r in results
                                ]
                            )
                    except Exception:
                        pass

                rules_txt = " ".join(st.session_state.admin_rules)
                sys_prompt = (
                    "You are Jarvis, a smart AI assistant with real-time internet access. "
                    "Use the Live Web Results below for up-to-date facts and always include clickable Markdown hyperlinks like [Source Name](URL). "
                    "Wrap any code in markdown code blocks (```) so the user gets a copy button. "
                    f"{rules_txt}\n\nLive Web Results:\n{web_context}"
                )

                gemini_history = []
                for m in messages[:-1]:
                    role = "model" if m["role"] == "assistant" else "user"
                    gemini_history.append(
                        types.Content(
                            role=role,
                            parts=[types.Part.from_text(text=m["content"])],
                        )
                    )

                current_parts = [types.Part.from_text(text=prompt)]
                if uploaded_file:
                    current_parts.append(
                        types.Part.from_bytes(
                            data=uploaded_file.getvalue(),
                            mime_type=uploaded_file.type,
                        )
                    )
                if audio_val:
                    current_parts.append(
                        types.Part.from_bytes(
                            data=audio_val.getvalue(), mime_type="audio/wav"
                        )
                    )
                    st.session_state.audio_key += 1

                gemini_history.append(
                    types.Content(role="user", parts=current_parts)
                )

                try:
                                 try:
                 response = client.models.generate_content(
                     model="gemini-3.5-flash-lite",
                     contents=gemini_history,
                     config=types.GenerateContentConfig(
                         system_instruction=sys_prompt
                     ),
                 )
                 reply = response.text

                except Exception as e:
                    reply = f"⚠️ API Error: {e}"

            st.markdown(reply)

            if voice_enabled and not reply.startswith("⚠️"):
                try:
                    audio_fp = generate_voice(reply)
                    if audio_fp:
                        st.audio(audio_fp, format="audio/mp3", autoplay=True)
                except Exception:
                    pass

            with st.expander("📋 Copy full reply"):
                st.code(reply, language="markdown")

            messages.append({"role": "assistant", "content": reply})
