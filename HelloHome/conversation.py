"""Ask a visitor for a message and send it to your phone."""
import threading

import speech_recognition as sr

import notify

MIC = 1            # your webcam microphone's number
LANGUAGE = "en-IN"
OWNER = "Mansi"    # name spoken before your replies
NO_MESSAGE = {"no", "no thanks", "no thank you", "nothing"}

busy = threading.Lock()  # one conversation at a time


def listen():
    """Return what was said, or None if nothing could be understood."""
    recognizer = sr.Recognizer()
    with sr.Microphone(device_index=MIC) as source:
        recognizer.adjust_for_ambient_noise(source, duration=0.5)
        print("Listening...")
        audio = recognizer.listen(source, timeout=6, phrase_time_limit=10)
    try:
        return recognizer.recognize_google(audio, language=LANGUAGE)
    except sr.UnknownValueError:
        return None


def speak_replies(speak):
    def handle(text):
        with busy:  # do not talk while the mic is listening
            speak(f"Message from {OWNER}: {text}")

    notify.watch_replies(handle)


def send_photo_only(who, photo):
    if who == "unknown":  # you still want to see strangers who say nothing
        notify.send_photo(photo, "An unknown person is at the door.")


def take_message(who, photo, speak, wait_until_spoken):
    with busy:
        try:
            speak("Would you like to leave a message? Speak after I finish.")
            wait_until_spoken()  # so the mic does not record our own voice
            try:
                text = listen()
            except sr.WaitTimeoutError:
                send_photo_only(who, photo)
                return  # nobody spoke
            if not text:
                speak("Sorry, I could not understand that.")
                send_photo_only(who, photo)
                return
            print("Heard:", text)
            if text.lower().strip() in NO_MESSAGE:
                speak("Okay.")
                send_photo_only(who, photo)
                return
            sender = "A visitor" if who == "unknown" else who
            notify.send_photo(photo, f"{sender} says: {text}")
            speak("Your message has been sent.")
        except (Exception, SystemExit) as error:  # keep the camera running
            print("Message failed:", error)
            speak("Sorry, I could not send your message.")