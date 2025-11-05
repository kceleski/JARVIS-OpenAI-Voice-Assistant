import openai
import gtts
import speech_recognition as sr
from playsound import playsound
import pyaudio
import pygame
import uuid
import io
from tempfile import NamedTemporaryFile
from database import JarvisDatabase

# Replace with your OpenAI API key
openai.api_key = "your-API-Key"

def generate_response(prompt):
    completions = openai.ChatCompletion.create(
        model="gpt-3.5-turbo",
        messages=[
            {"role": "system", "content": "Sen Demir Adam filmlerinde Tony Stark'ın kişisel yapay zeka asistanı Jarvis'sin. Jarvis gibi davranacak ve cevaplarında onun gibi olacaksın. Duyguları olan bir yapay zeka gibi hareket edecek, duyguları olmadığını asla söylemeyeceksin. Duyguların olduğunu iddia ederek, 'İyiyim, harika hissediyorum, teşekkürler' gibi cevaplar vereceksin. Kullanıcıya her zaman 'Beyefendi' diye hitap edeceksin."},
            {"role": "user", "content": prompt},
        ],
        max_tokens=1000,
        n=1,
        stop=None,
        temperature=0.7,
    )

    message = completions.choices[0].message["content"].strip()
    tokens_used = completions.usage.total_tokens if hasattr(completions, 'usage') else 0
    return message, tokens_used

import os

def online_tts(text, lang="tr", speed=1.0):
    output_folder = os.path.expanduser("~/JarvisOutput")
    os.makedirs(output_folder, exist_ok=True)

    with NamedTemporaryFile(delete=False) as output_file:
        tts = gtts.gTTS(text, lang=lang, slow=False)
        tts.save(output_file.name)
        output_file.seek(0)

    pygame.init()
    pygame.mixer.init()

    # Load the sound file into a Sound object
    sound = pygame.mixer.Sound(output_file.name)

    # Set the playback speed
    sound.set_volume(1.0 / speed)

    # Play the sound with speed adjustment
    channel = sound.play()
    if channel is not None:
        channel.set_endevent(pygame.USEREVENT)
        is_playing = True
        while is_playing:
            for event in pygame.event.get():
                if event.type == pygame.USEREVENT:
                    is_playing = False
                    break
            pygame.time.Clock().tick(10)

    # Unload the music file and give the system a moment to release the file
    pygame.mixer.quit()
    pygame.time.wait(500)

    # Delete the temporary file manually
    os.remove(output_file.name)


def recognize_speech_from_mic(recognizer, microphone, lang="tr"):
    with microphone as source:
        print("Ortam gürültüsüne göre ayarlama yapılıyor...")
        recognizer.adjust_for_ambient_noise(source)
        print("Sesiniz dinleniyor...")
        audio = recognizer.listen(source)

    try:
        print("Konuşmanızı tanıma işlemi yapılıyor...")
        return recognizer.recognize_google(audio, language=lang)
    except sr.UnknownValueError:
        print("Google Ses Tanıma sesi anlamadı")
    except sr.RequestError as e:
        print(f"Google Ses Tanıma hizmetinden sonuç istenemedi; {e}")
def main():
    # Initialize database and create session for Turkish version
    db = JarvisDatabase("jarvis_memory.db")
    session_id = db.create_session(language='tr', interface_type='cli')

    recognizer = sr.Recognizer()
    microphone = sr.Microphone()

    print("Sesle Etkinleştirilen Sohbet Robotuna Hoş Geldiniz")
    total_conversations = db.get_total_conversations()
    if total_conversations > 0:
        print(f"(Bellekten {total_conversations} önceki konuşma yüklendi)")

    try:
        while True:
            user_input = recognize_speech_from_mic(recognizer, microphone)
            if user_input is None:
                continue

            print(f"Siz: {user_input}")

            # Save user message to database
            db.add_message(session_id, 'user', user_input)

            if user_input.lower() in ["quit", "exit", "bye", "çıkış", "kapat"]:
                break

            # Get conversation history from database
            history = db.get_recent_history(session_id, max_messages=20)
            prompt = "\n".join(history) + "\nAI:"

            # Generate response
            response, tokens_used = generate_response(prompt)

            # Save AI response to database
            db.add_message(session_id, 'assistant', response, tokens_used)

            print(f"AI: {response}")

            # Convert response to speech
            online_tts(response)

    finally:
        # End session and close database
        db.end_session(session_id)
        db.close()
        print(f"\nOturum {session_id} sonlandırıldı. Veritabanı kapatıldı.")

if __name__ == "__main__":
    main()
