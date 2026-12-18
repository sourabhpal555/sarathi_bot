# Saarthi Telegram Bot: Two-Way Voice Messaging, Automated Calling &amp; Follow-Up
import os
import asyncio
import tempfile
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler, MessageHandler, filters
from gtts import gTTS
import speech_recognition as sr
from pydub import AudioSegment
from twilio.rest import Client

# Environment Variables (GitHub Secrets / Server Env में सेट करें)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "YOUR_TELEGRAM_BOT_TOKEN")
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "YOUR_TWILIO_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "YOUR_TWILIO_TOKEN")
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER", "+1234567890")

twilio_client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

def text_to_voice_ogg(text: str, lang: str = "hi") -&gt; str:
    """टेक्स्ट को Telegram के लिए OGG वॉयस नोट में बदलता है"""
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as mp3_file:
        mp3_path = mp3_file.name
    ogg_path = mp3_path.replace(".mp3", ".ogg")
    tts = gTTS(text=text, lang=lang)
    tts.save(mp3_path)
    AudioSegment.from_mp3(mp3_path).export(ogg_path, format="ogg", codec="libopus")
    os.remove(mp3_path)
    return ogg_path

def ogg_to_text(ogg_path: str, lang: str = "hi-IN") -&gt; str:
    """Telegram वॉयस नोट (OGG) को टेक्स्ट में बदलता है"""
    wav_path = ogg_path.replace(".ogg", ".wav")
    AudioSegment.from_ogg(ogg_path).export(wav_path, format="wav")
    recognizer = sr.Recognizer()
    with sr.AudioFile(wav_path) as source:
        audio_data = recognizer.record(source)
    os.remove(wav_path)
    try:
        return recognizer.recognize_google(audio_data, language=lang)
    except sr.UnknownValueError:
        return ""

async def send_voice_followup(context: ContextTypes.DEFAULT_TYPE):
    """तय समय बाद ऑटोमैटिक वॉयस फॉलो-अप भेजता है"""
    job = context.job
    chat_id = job.chat_id
    followup_text = job.data.get("text", "नमस्ते! यह आपका सारथी वॉयस फॉलो-अप रिमाइंडर है।")
    ogg_path = await asyncio.to_thread(text_to_voice_ogg, followup_text)
    with open(ogg_path, "rb") as voice:
        await context.bot.send_voice(chat_id=chat_id, voice=voice, caption="🔔 वॉयस फॉलो-अप")
    os.remove(ogg_path)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = (
        "नमस्ते! मैं आपका सारथी बॉट हूँ।\n"
        "• मुझे वॉयस नोट भेजें — मैं सुनकर वॉयस में जवाब दूँगा (Two-Way Voice)।\n"
        "• /call +91XXXXXXXXXX संदेश — ऑटोमैटिक वॉयस कॉल करने के लिए।\n"
        "• /followup 60 संदेश — 60 सेकंड बाद वॉयस फॉलो-अप पाने के लिए।"
    )
    await update.message.reply_text(msg)

async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """यूज़र का वॉयस नोट सुनता है और वॉयस नोट में ही जवाब भेजता है"""
    voice_file = await update.message.voice.get_file()
    with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tmp:
        ogg_in = tmp.name
    await voice_file.download_to_drive(ogg_in)

    user_text = await asyncio.to_thread(ogg_to_text, ogg_in)
    os.remove(ogg_in)

    if not user_text:
        reply_text = "माफ़ कीजिए, आपकी आवाज़ साफ़ सुनाई नहीं दी। कृपया दोबारा बोलें।"
    else:
        # यहाँ आप अपना AI या कस्टम लॉजिक जोड़ सकते हैं
        reply_text = f"आपने कहा: {user_text}। मैं आपकी कैसे मदद करूँ?"

    ogg_out = await asyncio.to_thread(text_to_voice_ogg, reply_text)
    with open(ogg_out, "rb") as voice_out:
        await update.message.reply_voice(voice=voice_out, caption=reply_text)
    os.remove(ogg_out)

async def make_call(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Twilio के ज़रिए ऑटोमैटिक फोन कॉल करता है"""
    if len(context.args) &lt; 2:
        await update.message.reply_text("सही तरीका: /call +919876543210 नमस्ते, यह सारथी से कॉल है।")
        return
    to_number = context.args[0]
    call_message = " ".join(context.args[1:])
    twiml = f'&lt;Response&gt;&lt;Say language="hi-IN"&gt;{call_message}&lt;/Say&gt;&lt;/Response&gt;'
    try:
        call = await asyncio.to_thread(
            twilio_client.calls.create,
            to=to_number,
            from_=TWILIO_PHONE_NUMBER,
            twiml=twiml
        )
        await update.message.reply_text(f"📞 {to_number} पर कॉल शुरू कर दी गई है (Call SID: {call.sid})।")
    except Exception as e:
        await update.message.reply_text(f"कॉल करने में समस्या आई: {e}")

async def schedule_followup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """तय समय (सेकंड) बाद वॉयस फॉलो-अप शेड्यूल करता है"""
    if len(context.args) &lt; 2 or not context.args[0].isdigit():
        await update.message.reply_text("सही तरीका: /followup 60 मीटिंग के लिए तैयार हो जाइए।")
        return
    delay_seconds = int(context.args[0])
    followup_text = " ".join(context.args[1:])
    context.job_queue.run_once(
        send_voice_followup,
        when=delay_seconds,
        chat_id=update.effective_chat.id,
        data={"text": followup_text}
    )
    await update.message.reply_text(f"⏰ {delay_seconds} सेकंड बाद वॉयस फॉलो-अप सेट कर दिया गया है।")

if __name__ == "__main__":
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("call", make_call))
    app.add_handler(CommandHandler("followup", schedule_followup))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    print("Saarthi Voice &amp; Calling Bot is running...")
    app.run_polling()
