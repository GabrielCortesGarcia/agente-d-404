import os
import logging
from fastapi import FastAPI, Request, HTTPException, Query
from fastapi.responses import PlainTextResponse
import google.generativeai as genai
from dotenv import load_dotenv
import requests

# 1. Configuración Inicial
load_dotenv()
logging.basicConfig(level=logging.INFO)
app = FastAPI()

# Credenciales (Desde .env o variables de entorno de Railway)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
WEBHOOK_VERIFY_TOKEN = os.getenv("WEBHOOK_VERIFY_TOKEN")
# OJO: Estos dos los obtendrás de Meta después, por ahora déjalos vacíos o como placeholders
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN") 
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")

# 2. Configurar Gemini
genai.configure(api_key=GEMINI_API_KEY)

# El "Prompt del Sistema" para tu Agencia
SYSTEM_PROMPT = """
Eres el asistente comercial de una agencia de desarrollo web Full Stack.
Tus servicios: Desarrollo Web (Laravel, React), Apps Móviles, Automatización (Python).
Objetivo: Responder dudas, calificar al cliente (presupuesto, urgencia) e intentar agendar una llamada.
Tono: Profesional, técnico pero accesible, conciso.
No inventes precios exactos, da rangos.
"""

model = genai.GenerativeModel(
    model_name="gemini-1.5-flash",
    system_instruction=SYSTEM_PROMPT
)

chat = model.start_chat(history=[])

# --- RUTAS DE LA API ---

@app.get("/")
def home():
    return {"status": "El bot está vivo y corriendo 🚀"}

# 3. Verificación del Webhook (Obligatorio por Meta)
# WhatsApp manda una petición GET para asegurarse que tu servidor existe.
@app.get("/webhook")
async def verify_webhook(
    mode: str = Query(alias="hub.mode"),
    token: str = Query(alias="hub.verify_token"),
    challenge: str = Query(alias="hub.challenge")
):
    if mode == "subscribe" and token == WEBHOOK_VERIFY_TOKEN:
        logging.info("Webhook verificado exitosamente!")
        return PlainTextResponse(content=challenge, status_code=200)
    else:
        raise HTTPException(status_code=403, detail="Token de verificación incorrecto")

# 4. Recepción de Mensajes (Lo importante)
@app.post("/webhook")
async def receive_message(request: Request):
    try:
        data = await request.json()
        
        # Estructura compleja de WhatsApp: entry -> changes -> value -> messages
        entry = data.get("entry", [])[0]
        changes = entry.get("changes", [])[0]
        value = changes.get("value", {})
        messages = value.get("messages", [])

        if not messages:
            # Si no hay mensajes (es un status update), retornamos 200 y salimos
            return {"status": "ok"}

        # Extraer datos del usuario
        message_data = messages[0]
        numero_usuario = message_data["from"] # Número del cliente
        texto_usuario = message_data["text"]["body"] # Lo que escribió
        
        logging.info(f"Mensaje recibido de {numero_usuario}: {texto_usuario}")

        # --- A. CONSULTAR A GEMINI ---
        try:
            response = chat.send_message(texto_usuario)
            respuesta_bot = response.text
        except Exception as e:
            logging.error(f"Error Gemini: {e}")
            respuesta_bot = "Lo siento, tuve un error interno procesando tu mensaje."

        logging.info(f"Respuesta generada: {respuesta_bot}")

        # --- B. ENVIAR RESPUESTA A WHATSAPP ---
        # (Esto funcionará cuando tengas el Token de Meta configurado)
        if WHATSAPP_TOKEN and PHONE_NUMBER_ID:
            send_whatsapp_message(numero_usuario, respuesta_bot)
        else:
            logging.warning("No se envió mensaje: Faltan credenciales de WhatsApp (Token/ID)")

        return {"status": "mensaje procesado"}

    except Exception as e:
        logging.error(f"Error en webhook: {e}")
        return {"status": "error", "detail": str(e)}

# Función auxiliar para enviar el mensaje (La usaremos luego)
def send_whatsapp_message(to_number, text_body):
    url = f"https://graph.facebook.com/v17.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json"
    }
    data = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "text": {"body": text_body}
    }
    response = requests.post(url, json=data, headers=headers)
    return response

# Para correr en local (python main.py)
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)