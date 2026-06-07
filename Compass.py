import streamlit as st
import speech_recognition as sr
import os
import pandas as pd
from io import StringIO
import google.generativeai as genai
import pyttsx3
from googletrans import Translator
from gtts import gTTS
import io
import base64
import hashlib
import hmac
import plotly.express as px
import plotly.graph_objects as go
import requests
import json
import secrets
from datetime import datetime
import time
from pymongo import MongoClient
from schemes_data import schemes
from vector_db import initialize_vector_db

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# After line 21 (after all imports)
st.markdown("""
<style>
    .main-header {
        text-align: center;
        background: linear-gradient(90deg, #1e3a8a, #3b82f6);
        color: white;
        padding: 1rem;
        border-radius: 10px;
        margin-bottom: 2rem;
    }
    .scheme-card {
        background: #f8fafc;
        border-left: 4px solid #3b82f6;
        padding: 1rem;
        margin: 1rem 0;
        border-radius: 5px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
    .scheme-name {
        font-weight: bold;
        color: #1e40af;
        font-size: 1.2em;
        margin-bottom: 0.5rem;
    }
    .scheme-details {
        color: #374151;
        margin: 0.3rem 0;
    }
    .ai-recommendation {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        padding: 1rem;
        border-radius: 10px;
        margin: 1rem 0;
        box-shadow: 0 4px 8px rgba(0,0,0,0.1);
    }
    .ai-title {
        font-weight: bold;
        font-size: 1.1em;
        margin-bottom: 0.5rem;
        display: flex;
        align-items: center;
    }
    .relevance-score {
        background: #10b981;
        color: white;
        padding: 0.2rem 0.5rem;
        border-radius: 15px;
        font-size: 0.8em;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)

# MongoDB connection (replace with your actual connection string)
MONGO_URI = "mongodb://localhost:27017/"
client = MongoClient(MONGO_URI)
db = client["citizen_compass_db"]
user_collection = db["user_data"]

if 'user_data' not in st.session_state:
    st.session_state.user_data = {}

def load_users_db():
    try:
        if os.path.exists('users.json'):
            with open('users.json', 'r') as f:
                return json.load(f)
        return {}
    except:
        return {}

def save_users_db():
    try:
        with open('users.json', 'w') as f:
            json.dump(st.session_state.users_db, f)
    except:
        pass

PASSWORD_HASH_PREFIX = "pbkdf2_sha256$"
PASSWORD_HASH_ITERATIONS = 260000

def hash_password(password):
    salt = secrets.token_hex(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        PASSWORD_HASH_ITERATIONS,
    ).hex()
    return f"{PASSWORD_HASH_PREFIX}{salt}${password_hash}"

def verify_password(password, stored_password):
    if not stored_password:
        return False

    if not stored_password.startswith(PASSWORD_HASH_PREFIX):
        return hmac.compare_digest(stored_password, password)

    try:
        _, salt, expected_hash = stored_password.split("$", 2)
    except ValueError:
        return False

    actual_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        PASSWORD_HASH_ITERATIONS,
    ).hex()
    return hmac.compare_digest(actual_hash, expected_hash)

if 'users_db' not in st.session_state:
    st.session_state.users_db = load_users_db()

# State and District data
STATES_DISTRICTS = {
    'Maharashtra': ['Ahilyanagar', 'Akola', 'Amravati' , 'Chhatrapati Sambhajinagar','Beed','Bhandara','Buldhana','Chandrapur','Dhule','Gadchiroli','Gondia','Hingoli','Jalgaon', 'Jalna','Kolhapur','Latur','Mumbai City','Mumbai Suburban','Nagpur','Nanded','Nandurbar','Nashik','Osmanabad','Palghar','Parbhani','Pune','Raigad','Ratnagiri','Sangli','Satara','Sindhudurg','Solapur','Thane','Wardha','Washim','Yavatmal'],
    'Delhi': ['New Delhi', 'North Delhi', 'South Delhi', 'East Delhi', 'West Delhi'],
    'Karnataka': ['Bagalkot','Ballari','Belgavi','Bengaluru Rural','Bengaluru Urban','Bidar','Chamarajnagar','Chikballapur','Chikkamagaluru','Chitradurga','Dakshina Kanada','Davangere','Dharwad','Gadag','Hassan','Haveri','Kalaburgi','Kodagu','Kolar','Koppal','Mandya','Mysuru','Raichur','Ramanagara','Shivamogga','Tumakuru','Udupi','Uttara Kannada','Vijayapura','Vijayanagara','Yadgir'],
    'Tamil Nadu': ['Chennai', 'Coimbatore', 'Madurai', 'Tiruchirappalli', 'Salem'],
    'Gujarat': ['Ahmedabad', 'Surat', 'Vadodara', 'Rajkot', 'Bhavnagar'],
    'West Bengal': ['Kolkata', 'Howrah', 'Durgapur', 'Asansol', 'Siliguri'],
    'Rajasthan': ['Jaipur', 'Jodhpur', 'Udaipur', 'Kota', 'Bikaner'],
    'Uttar Pradesh': ['Lucknow', 'Kanpur', 'Ghaziabad', 'Agra', 'Varanasi']
}

AGE_CATEGORIES = [
    '18-25 years',
    '26-35 years', 
    '36-45 years',
    '46-55 years',
    '56-65 years',
    '65+ years'
]

def multilingual_speech_recognition(language='en'):
    """Record and recognize speech in multiple languages"""
    recognizer = sr.Recognizer()
    try:
        with sr.Microphone() as source:
            ui_lang = st.session_state.get('selected_language', 'en')
            st.info(get_ui_text('listening', ui_lang))
            recognizer.adjust_for_ambient_noise(source, duration=1)
            audio = recognizer.listen(source, timeout=30, phrase_time_limit=30)
        # Language mapping for speech recognition
        speech_lang_map = {
            'hi': 'hi-IN', 'bn': 'bn-IN', 'te': 'te-IN', 'mr': 'mr-IN',
            'ta': 'ta-IN', 'gu': 'gu-IN', 'kn': 'kn-IN', 'ml': 'ml-IN',
            'pa': 'pa-IN', 'sd': 'sd-IN','ks': 'ks-IN', 'ne': 'ne-IN',
            'kok': 'kok-IN','mai': 'mai-IN','sa': 'sa-IN','doi': 'doi-IN','bod': 'bod-IN',
            'mni': 'mni-IN','ur': 'ur-PK', 'ar': 'ar-SA', 'en': 'en-IN'
        }
        speech_lang = speech_lang_map.get(language, 'en-IN')
        try:
            query = recognizer.recognize_google(audio, language=speech_lang)
            return query
        except:
            query = recognizer.recognize_google(audio, language='en-IN')
            return query
    except sr.WaitTimeoutError:
        ui_lang = st.session_state.get('selected_language', 'en')
        st.error("â° Timeout: No speech detected" if ui_lang == 'en' else get_ui_text('timeout_error', ui_lang))
        return None
    except sr.UnknownValueError:
        ui_lang = st.session_state.get('selected_language', 'en')
        st.error("âŒ Sorry, could not understand the audio" if ui_lang == 'en' else get_ui_text('audio_error', ui_lang))
        return None
    except Exception as e:
        st.error(f"âŒ An error occurred: {e}")
        return None
def get_ui_text(key, lang='en'):
    # Simple fallback for missing function
    return key

def login_page():
    # Paste your login/signup/guest UI code here (lines 23â€“120)
    # Use st.session_state.page = 'gender' to move to next page after login/signup/guest
    st.title("ðŸ  Welcome to Citizen Compass App")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.subheader("ðŸ” Login")
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            login_btn = st.form_submit_button("Login")
            
            if login_btn:
                if username in st.session_state.users_db:
                    user_record = st.session_state.users_db[username]
                    stored_password = user_record.get('password_hash') or user_record.get('password')
                    if verify_password(password, stored_password):
                        if 'password_hash' not in user_record:
                            user_record['password_hash'] = hash_password(password)
                            user_record.pop('password', None)
                            save_users_db()
                        st.session_state.current_user = username
                        st.session_state.is_guest = False
                        st.session_state.user_data['name'] = user_record.get('name', '')
                        st.session_state.page = 'gender'
                        st.session_state.page = 'gender'
                        st.success("Login successful!")
                        st.rerun()
                    else:
                        st.error("Incorrect password!")
                else:
                    st.error("User not found!")
    
    with col2:
        st.subheader("ðŸ“ Sign Up")
        with st.form("signup_form"):
            new_username = st.text_input("Choose Username")
            new_password = st.text_input("Choose Password", type="password")
            confirm_password = st.text_input("Confirm Password", type="password")
            email = st.text_input("Email")
            name = st.text_input("Name")
            signup_btn = st.form_submit_button("Sign Up")
            
            if signup_btn:
                if new_username and new_password and email:
                    if new_password == confirm_password:
                        if new_username not in st.session_state.users_db:
                            st.session_state.users_db[new_username] = {
                                'password_hash': hash_password(new_password),
                                'email': email,
                                'name': name,
                                'created_at': datetime.now().isoformat()
                            }
                            save_users_db()
                            st.session_state.current_user = new_username
                            st.session_state.is_guest = False
                            st.session_state.user_data['name'] = name
                            st.session_state.page = 'gender'
                            st.success("Account created successfully!")
                            st.rerun()
                        else:
                            st.error("Username already exists!")
                    else:
                        st.error("Passwords don't match!")
                else:
                    st.error("Please fill all fields!")
    
    with col3:
        st.subheader("ðŸ‘¤ Guest User")
        st.write("Continue without creating an account")
        if st.button("Continue as Guest", type="primary"):
            st.session_state.current_user = f"Guest_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            st.session_state.is_guest = True
            st.session_state.page = 'gender'
            st.rerun()

def gender_page():
    # Paste your gender selection UI code here
    st.title("ðŸ‘¥ Select Your Gender")
    
    if st.session_state.is_guest:
        st.info(f"Welcome, {st.session_state.current_user}!")
    else:
        st.info(f"Welcome back, {st.session_state.current_user}!")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        if st.button("ðŸš¹ Male", use_container_width=True, type="primary"):
            st.session_state.user_data['gender'] = 'Male'
            st.session_state.page = 'age'
            st.rerun()
    
    with col2:
        if st.button("ðŸšº Female", use_container_width=True, type="primary"):
            st.session_state.user_data['gender'] = 'Female'
            st.session_state.page = 'age'
            st.rerun()
    
    with col3:
        if st.button("âš§ï¸ Transgender", use_container_width=True, type="primary"):
            st.session_state.user_data['gender'] = 'Transgender'
            st.session_state.page = 'age'
            st.rerun()
    
    if st.button("â† Back to Login", type="secondary"):
        st.session_state.page = 'login'
        st.rerun()

def age_page():
    # Paste your age selection UI code here
    st.title("ðŸŽ‚ Select Your Age Category")
    
    st.info(f"Gender selected: {st.session_state.user_data.get('gender', 'Not selected')}")
    
    for age_cat in AGE_CATEGORIES:
        if st.button(f"ðŸ“… {age_cat}", use_container_width=True):
            st.session_state.user_data['age_category'] = age_cat
            st.session_state.page = 'location'
            st.rerun()
    
    col1, col2 = st.columns(2)
    with col1:
        if st.button("â† Back to Gender", type="secondary"):
            st.session_state.page = 'gender'
            st.rerun()

def location_page():
    # Paste your location selection UI code here
    st.title("ðŸ“ Select Your Location")
    
    st.info(f"Gender: {st.session_state.user_data.get('gender')} | Age: {st.session_state.user_data.get('age_category')}")
    
    # State selection
    state = st.selectbox("Select State:", [''] + list(STATES_DISTRICTS.keys()))
    
    if state:
        # District selection
        district = st.selectbox("Select District:", [''] + STATES_DISTRICTS[state])
        
        if district:
            if st.button("Continue", type="primary"):
                st.session_state.user_data['state'] = state
                st.session_state.user_data['district'] = district
                st.session_state.page = 'voice'
                st.rerun()
    
    if st.button("â† Back to Age", type="secondary"):
        st.session_state.page = 'age'
        st.rerun()

def voice_page():
    # Paste your voice input UI code here
    # After completion, set st.session_state.page = 'main_ui' and st.rerun()
    st.title("ðŸŽ¤ Voice Input")
    
    # Display collected information
    with st.expander("ðŸ“‹ Your Information", expanded=True):
        for key, value in st.session_state.user_data.items():
            st.write(f"**{key.title()}:** {value}")
    
    st.subheader("Voice to Text")
    
    # # Method 1: Audio file upload
    # st.write("**Option 1: Upload Audio File**")
    # uploaded_file = st.file_uploader("Upload an audio file", type=['wav', 'mp3', 'ogg', 'm4a'])
    
    # if uploaded_file is not None:
    #     st.audio(uploaded_file)
    #     if st.button("Convert Audio to Text"):
    #         try:
    #             # Save uploaded file temporarily
    #             with tempfile.NamedTemporaryFile(delete=False, suffix='.wav') as tmp_file:
    #                 tmp_file.write(uploaded_file.getvalue())
    #                 tmp_file_path = tmp_file.name
                
    #             # Initialize recognizer
    #             r = sr.Recognizer()
    #             with sr.AudioFile(tmp_file_path) as source:
    #                 audio = r.record(source)
    #                 text = r.recognize_google(audio)
    #                 st.session_state.user_data['voice_text'] = text
    #                 st.success("Voice converted to text successfully!")
    #                 st.write("**Converted Text:**")
    #                 st.write(text)
                
    #             # Clean up temp file
    #             os.unlink(tmp_file_path)
                
    #         except sr.UnknownValueError:
    #             st.error("Could not understand the audio")
    #         except sr.RequestError as e:
    #             st.error(f"Could not request results; {e}")
    #         except Exception as e:
    #             st.error(f"An error occurred: {e}")
    
    # ...existing code...

    st.write("**Option 1: Speak Using Mic**")
    if st.button("ðŸŽ¤ Speak Now", key="voice_mic_btn"):
        voice_text = multilingual_speech_recognition(language=st.session_state.get('selected_language', 'en'))
        if voice_text:
            st.session_state.voice_text_editable = voice_text
            st.success(f"Recognized: {voice_text}")
            st.rerun()

    # Editable text input for voice (or manual) entry
    st.write("**Option 2: Type or Edit Your Message**")
    voice_text_editable = st.session_state.get('voice_text_editable', "")
    text_input = st.text_area("Enter your message here:", value=voice_text_editable, height=100, key="voice_text_area")

    if st.button("Save Text", key="save_voice_text"):
        if text_input:
            st.session_state.user_data['voice_text'] = text_input
            st.session_state.voice_text_editable = text_input
            st.success("Text saved successfully!")
        # Display saved voice/text data
    if 'voice_text' in st.session_state.user_data:
        st.subheader("ðŸ’¬ Your Message")
        st.write(st.session_state.user_data['voice_text'])
    
    # Navigation and completion
    col1, col2, col3 = st.columns(3)
    
    with col1:
        if st.button("â† Back to Location", type="secondary"):
            st.session_state.page = 'location'
            st.rerun()
    
    with col2:
        if st.button("ðŸ”„ Start Over"):
            # Reset all data
            st.session_state.user_data = {}
            st.session_state.current_user = None
            st.session_state.is_guest = False
            st.session_state.page = 'login'
            st.rerun()
    
    with col3:
        if st.button("âœ… Complete", type="primary"):
            # Save user data (in production, save to database)
            completion_data = {
                'user': st.session_state.current_user,
                'is_guest': st.session_state.is_guest,
                'data': st.session_state.user_data,
                'completed_at': datetime.now().isoformat()
            }
            
             # --- Add this block to save to MongoDB ---
            try:
                user_collection.insert_one(completion_data)
                st.success("User data saved to MongoDB!")
            except Exception as e:
                st.error(f"Failed to save to MongoDB: {e}")
                # --- End MongoDB block ---

            # Show completion message
            st.balloons()
            st.success("ðŸŽ‰ Data collection completed successfully!")
            st.subheader("ðŸ“Š Final Summary")
            st.json(completion_data)

            # Switch to main Citizen Compass UI
            st.session_state.page = 'main_ui'
            st.rerun()

if 'page' not in st.session_state:
    st.session_state.page = 'login'

if st.session_state.page == 'login':
    login_page()
    st.stop()
elif st.session_state.page == 'gender':
    gender_page()
    st.stop()
elif st.session_state.page == 'age':
    age_page()
    st.stop()
elif st.session_state.page == 'location':
    location_page()
    st.stop()
elif st.session_state.page == 'voice':
    voice_page()
    st.stop()
elif st.session_state.page == 'main_ui':
    # Main Citizen Compass UI code starts here
    pass  # Remove this and let your main UI code run


# Configure page
st.set_page_config(
    page_title="Citizen Compass App",
    page_icon="ðŸ ",
    layout="wide"
)

# Initialize session state
def initialize_session_state():
    if 'page' not in st.session_state:
        st.session_state.page = 'login'
    if 'user_data' not in st.session_state:
        st.session_state.user_data = {}
    if 'users_db' not in st.session_state:
        st.session_state.users_db = load_users_db()
    if 'current_user' not in st.session_state:
        st.session_state.current_user = None
    if 'is_guest' not in st.session_state:
        st.session_state.is_guest = False

# Load/Save user database (in production, use proper database)
def load_users_db():
    try:
        if os.path.exists('users.json'):
            with open('users.json', 'r') as f:
                return json.load(f)
        return {}
    except:
        return {}

def save_users_db():
    try:
        with open('users.json', 'w') as f:
            json.dump(st.session_state.users_db, f)
    except:
        pass



if 'page' not in st.session_state:
    st.session_state.page = 'login'

if st.session_state.page == 'login':
    login_page()
    st.stop()
elif st.session_state.page == 'gender':
    gender_page()
    st.stop()
elif st.session_state.page == 'age':
    age_page()
    st.stop()
elif st.session_state.page == 'location':
    location_page()
    st.stop()
elif st.session_state.page == 'voice':
    voice_page()
    st.stop()
# After onboarding, set st.session_state.page = 'main_ui'

# Language Configuration
SUPPORTED_LANGUAGES = {
    'en': {'name': 'English', 'native': 'English', 'flag': 'ðŸ‡ºðŸ‡¸', 'rtl': False},
    'hi': {'name': 'Hindi', 'native': 'à¤¹à¤¿à¤‚à¤¦à¥€', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'bn': {'name': 'Bengali', 'native': 'à¦¬à¦¾à¦‚à¦²à¦¾', 'flag': 'ðŸ‡§ðŸ‡©', 'rtl': False},
    'te': {'name': 'Telugu', 'native': 'à°¤à±†à°²à±à°—à±', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'mr': {'name': 'Marathi', 'native': 'à¤®à¤°à¤¾à¤ à¥€', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'ta': {'name': 'Tamil', 'native': 'à®¤à®®à®¿à®´à¯', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'gu': {'name': 'Gujarati', 'native': 'àª—à«àªœàª°àª¾àª¤à«€', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'kn': {'name': 'Kannada', 'native': 'à²•à²¨à³à²¨à²¡', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'ml': {'name': 'Malayalam', 'native': 'à´®à´²à´¯à´¾à´³à´‚', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'pa': {'name': 'Punjabi', 'native': 'à¨ªà©°à¨œà¨¾à¨¬à©€', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'or': {'name': 'Odia', 'native': 'à¬“à¬¡à¬¼à¬¿à¬†', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'as': {'name': 'Assamese', 'native': 'à¦…à¦¸à¦®à§€à¦¯à¦¼à¦¾', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'sd': {'name': 'Sindhi', 'native': 'à¤¸à¤¿à¤¨à¥à¤§à¥€', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'ks': {'name': 'Kashmiri', 'native': 'à¤•à¤¶à¥à¤®à¥€à¤°à¥€', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'ne': {'name': 'Nepali', 'native': 'à¤¨à¥‡à¤ªà¤¾à¤²à¥€', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'kok': {'name': 'Konkani', 'native': 'à¤•à¥‹à¤‚à¤•à¤£à¥€', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'mai': {'name': 'Maithili', 'native': 'à¤®à¥ˆà¤¥à¤¿à¤²à¥€', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'sa': {'name': 'Sanskrit', 'native': 'à¤¸à¤‚à¤¸à¥à¤•à¥ƒà¤¤à¤®à¥', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'doi': {'name': 'Dogri', 'native': 'à¤¡à¥‹à¤—à¤°à¥€', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'bho': {'name': 'Bodo', 'native': 'à¤¬à¤¡à¤¼à¥‹', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},  # Actually Bodo is "à¤¬à¤°'/à¤¬à¤¡à¤¼à¥‹" in native
    'mni': {'name': 'Manipuri (Meitei)', 'native': 'ê¯ƒê¯¤ê¯‡ê¯©ê¯‚ê¯£ê¯Ÿ', 'flag': 'ðŸ‡®ðŸ‡³', 'rtl': False},
    'ur': {'name': 'Urdu', 'native': 'Ø§Ø±Ø¯Ùˆ', 'flag': 'ðŸ‡µðŸ‡°', 'rtl': True},
    'ar': {'name': 'Arabic', 'native': 'Ø§Ù„Ø¹Ø±Ø¨ÙŠØ©', 'flag': 'ðŸ‡¸ðŸ‡¦', 'rtl': True},
}

# UI Translations for common elements
UI_TRANSLATIONS = {
    # ...your translation dictionary as shown above...
        'en': {
        'title': 'Citizen Compass',
        'subtitle': 'AI-Powered scheme discovery with personalized recommendations',
        'search_placeholder': 'e.g., health insurance for poor families',
        'search_button': 'Search Schemes',
        'chat_placeholder': 'Ask me anything about government schemes...',
        'ask_button': 'ðŸ’¬ Ask AI',
        'voice_button': 'ðŸŽ™ï¸ Voice',
        'listening': 'ðŸŽ¤ Listening... Please speak now!',
        'no_results': 'No relevant schemes found. Try different keywords.',
        'web_search': 'Searching the web for government schemes...',
        'ai_thinking': 'ðŸ¤– AI is thinking...',
        'favorites': 'Your Favorites',
        'add_to_favorites': 'Add to Favorites',
        'remove_from_favorites': 'Remove from Favorites',
        'export_csv': 'Export as CSV',
        'scheme_name': 'Scheme Name',
        'description': 'Description',
        'eligibility': 'Eligibility',
        'benefits': 'Benefits',
        'application_process': 'Application Process',
        'required_documents': 'Required Documents',
        'contact_info': 'Contact Information',
        'tips': 'Application Tips',
        'relevance_score': 'Relevance Score',
        'speak_response': 'ðŸ”Š Listen',
        'conversation_history': 'Conversation History',
        'clear_history': 'Clear History',
        'download_conversation': 'Download Chat',
        'language_detected': 'Language detected',
        'translation_notice': 'Content is automatically translated',
        'verify_official': 'Please verify from official sources',
        'search_results': 'Search Results',
        'chat_mode': 'Chat Mode',
        'search_mode': 'Search Mode',
        'analytics': 'Usage Analytics',
        'popular_searches': 'Popular Searches',
        'recent_schemes': 'Recently Added Schemes'
    },
    # Add 'hi', 'ur', etc. as needed
}
# Page configuration
st.set_page_config(
    page_title="Citizen Compass",
    page_icon="ðŸ›ï¸",
    layout="wide",
    initial_sidebar_state="expanded"
)

def get_ui_text(key, language='en'):
    """Get UI text in specified language"""
    if language in UI_TRANSLATIONS:
        return UI_TRANSLATIONS[language].get(key, UI_TRANSLATIONS['en'].get(key, key))
    return UI_TRANSLATIONS['en'].get(key, key)

# Configure Gemini AI
@st.cache_resource
def configure_gemini():
    """Configure Gemini AI with API key"""
    try:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            st.error("GEMINI_API_KEY is missing. Add it to your .env file.")
            return None

        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(os.getenv("GEMINI_MODEL", "gemini-2.0-flash-lite"))
        return model
    except Exception as e:
        st.error(f"Failed to configure Gemini AI: {str(e)}")
        return None

def multilingual_speech_recognition(language='en'):
    """Record and recognize speech in multiple languages"""
    recognizer = sr.Recognizer()
    
    try:
        with sr.Microphone() as source:
            ui_lang = st.session_state.get('selected_language', 'en')
            st.info(get_ui_text('listening', ui_lang))
            recognizer.adjust_for_ambient_noise(source, duration=1)
            audio = recognizer.listen(source, timeout=30, phrase_time_limit=30)
        
        # Language mapping for speech recognition
        speech_lang_map = {
            'hi': 'hi-IN', 'bn': 'bn-IN', 'te': 'te-IN', 'mr': 'mr-IN',
            'ta': 'ta-IN', 'gu': 'gu-IN', 'kn': 'kn-IN', 'ml': 'ml-IN',
            'pa': 'pa-IN', 'sd': 'sd-IN','ks': 'ks-IN', 'ne': 'ne-IN',
            'kok': 'kok-IN','mai': 'mai-IN','sa': 'sa-IN','doi': 'doi-IN','bod': 'bod-IN',   # Bodo (ISO code is "brx", but some APIs use "bod")'mni': 'mni-IN',,'ur': 'ur-PK', 'ar': 'ar-SA', 'en': 'en-IN'
        }
        
        speech_lang = speech_lang_map.get(language, 'en-IN')
        
        # Try to recognize in the selected language first
        try:
            query = recognizer.recognize_google(audio, language=speech_lang)
            return query
        except:
            # Fallback to English if the selected language fails
            query = recognizer.recognize_google(audio, language='en-IN')
            return query
            
    except sr.WaitTimeoutError:
        ui_lang = st.session_state.get('selected_language', 'en')
        st.error("â° Timeout: No speech detected" if ui_lang == 'en' else get_ui_text('timeout_error', ui_lang))
        return None
    except sr.UnknownValueError:
        ui_lang = st.session_state.get('selected_language', 'en')
        st.error("âŒ Sorry, could not understand the audio" if ui_lang == 'en' else get_ui_text('audio_error', ui_lang))
        return None
    except Exception as e:
        st.error(f"âŒ An error occurred: {e}")
        return None

@st.cache_resource
def initialize_translator():
    """Initialize Google Translator"""
    return Translator()

def translate_text(text, target_language, source_language='auto'):
    """Translate text using Google Translate"""
    if target_language == 'en' and source_language == 'auto':
        return text

    try:
        translator = st.session_state.get('translator')
        if not translator:
            translator = initialize_translator()
            st.session_state.translator = translator

        if isinstance(text, str) and text.strip():
            result = translator.translate(text, dest=target_language, src=source_language)
            return result.text
        return text
    except Exception as e:
        st.error(f"Translation error: {str(e)}")
        return text
# Custom CSS for better UI
st.markdown("""
<style>
    .main-header {
        text-align: center;
        background: linear-gradient(90deg, #1e3a8a, #3b82f6);
        color: white;
        padding: 1rem;
        border-radius: 10px;
        margin-bottom: 2rem;
    }
    .scheme-card {
        background: #6B9080;
        border-left: 4px solid #3b82f6;
        padding: 1rem;
        margin: 1rem 0;
        border-radius: 5px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
    .scheme-name {
        font-weight: bold;
        color: #1e40af;
        font-size: 1.2em;
        margin-bottom: 0.5rem;
    }
    .scheme-details {
        color: #374151;
        margin: 0.3rem 0;
    }
    .ai-recommendation {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        padding: 1rem;
        border-radius: 10px;
        margin: 1rem 0;
        box-shadow: 0 4px 8px rgba(0,0,0,0.1);
    }
    .ai-title {
        font-weight: bold;
        font-size: 1.1em;
        margin-bottom: 0.5rem;
        display: flex;
        align-items: center;
    }
    .relevance-score {
        background: #10b981;
        color: white;
        padding: 0.2rem 0.5rem;
        border-radius: 15px;
        font-size: 0.8em;
        font-weight: bold;
    }
    .chat-message {
        padding: 1rem;
        margin: 0.5rem 0;
        border-radius: 10px;
        max-width: 80%;
    }
    .user-message {
        background: #e0f2fe;
        margin-left: auto;
        border-left: 4px solid #2196f3;
    }
    .ai-message {
        background: #f3e5f5;
        margin-right: auto;
        border-left: 4px solid #9c27b0;
    }
    .web-search-result {
        background: #fff3cd;
        border-left: 4px solid #ffc107;
        padding: 1rem;
        margin: 1rem 0;
        border-radius: 5px;
    }
    .conversation-container {
        max-height: 500px;
        overflow-y: auto;
        border: 1px solid #e0e0e0;
        border-radius: 10px;
        padding: 1rem;
        background: #fafafa;
    }
</style>
""", unsafe_allow_html=True)

def search_web_for_schemes(query):
    """Search the web for government schemes when not found in vector database"""
    try:
        # Using a simple web search approach (you can integrate with actual search APIs)
        # For demo purposes, we'll use the Gemini model to provide web-like information
        gemini_model = st.session_state.get('gemini_model')
        if not gemini_model:
            return None
        
        web_search_prompt = f"""
        The user is looking for government schemes with this query: "{query}"
        
        This query was not found in our local database of schemes. Please provide comprehensive information about relevant government schemes from across India that match this query.
        
        Please provide:
        1. SCHEME_NAMES: List of relevant scheme names
        2. DESCRIPTIONS: Detailed descriptions of each scheme
        3. ELIGIBILITY: Who can apply for each scheme
        4. BENEFITS: What benefits each scheme provides
        5. APPLICATION_PROCESS: How to apply
        6. DOCUMENTS_NEEDED: Required documents
        7. WEBSITES: Official websites or portals
        8. CONTACT_INFO: Helpline numbers or offices
        
        Format your response clearly with section headers. Focus on accurate, up-to-date information about Indian government schemes.
        If you're not certain about specific details, mention that the user should verify from official sources.
        """
        
        response = gemini_model.generate_content(web_search_prompt)
        return response.text
        
    except Exception as e:
        st.error(f"Web search error: {str(e)}")
        return None
    
def enhance_scheme_with_gemini(query, scheme_metadata):
    """Enhance scheme information using Gemini LLM after vector search"""
    gemini_model = st.session_state.get('gemini_model')
    if not gemini_model:
        return scheme_metadata, 5, None
    try:
        prompt = f"""
        User Query: "{query}"
        
        Found Scheme Information:
        - Scheme Name: {scheme_metadata['name']}
        - Type: {scheme_metadata['type']}
        - State: {scheme_metadata['state']}
        - Description: {scheme_metadata['description']}
        - Eligibility: {scheme_metadata['eligibility']}
        
        Please enhance this scheme information by providing:
        
        1. RELEVANCE_SCORE: Rate relevance to user query (1-10) - provide only the number
        2. ENHANCED_DESCRIPTION: A more detailed and user-friendly description
        3. ENHANCED_ELIGIBILITY: Clearer eligibility criteria with examples
        4. APPLICATION_PROCESS: Step-by-step application process
        5. REQUIRED_DOCUMENTS: List of documents needed
        6. BENEFITS: Specific benefits and amounts
        7. TIMELINE: Application deadlines and processing time
        8. CONTACT_INFO: Where to apply and contact details
        9. TIPS: Important tips for successful application
        
        Format your response as:
        RELEVANCE_SCORE: [number]
        ENHANCED_DESCRIPTION: [enhanced description]
        ENHANCED_ELIGIBILITY: [enhanced eligibility]
        APPLICATION_PROCESS: [application steps]
        REQUIRED_DOCUMENTS: [document list]
        BENEFITS: [benefit details]
        TIMELINE: [timeline information]
        CONTACT_INFO: [contact information]
        TIPS: [application tips]
        """
        
        response = gemini_model.generate_content(prompt)
        enhancement_text = response.text
        
        # Parse the response
        enhanced_info = {}
        relevance_score = 5
        
        lines = enhancement_text.split('\n')
        current_section = None
        current_content = []
        
        for line in lines:
            line = line.strip()
            if line.startswith('RELEVANCE_SCORE:'):
                try:
                    relevance_score = float(line.split(':', 1)[1].strip())
                    relevance_score = min(max(relevance_score, 1), 10)
                except:
                    relevance_score = 5
            elif line.startswith(('ENHANCED_DESCRIPTION:', 'ENHANCED_ELIGIBILITY:', 'APPLICATION_PROCESS:', 
                               'REQUIRED_DOCUMENTS:', 'BENEFITS:', 'TIMELINE:', 'CONTACT_INFO:', 'TIPS:')):
                if current_section:
                    enhanced_info[current_section] = '\n'.join(current_content).strip()
                current_section = line.split(':', 1)[0]
                current_content = [line.split(':', 1)[1].strip()] if ':' in line else []
            elif current_section and line:
                current_content.append(line)
        
        # Add the last section
        if current_section:
            enhanced_info[current_section] = '\n'.join(current_content).strip()
        
        # Create enhanced metadata
        enhanced_metadata = scheme_metadata.copy()
        enhanced_metadata['original_description'] = scheme_metadata['description']
        enhanced_metadata['original_eligibility'] = scheme_metadata['eligibility']
        
        # Update with enhanced information
        if 'ENHANCED_DESCRIPTION' in enhanced_info:
            enhanced_metadata['description'] = enhanced_info['ENHANCED_DESCRIPTION']
        if 'ENHANCED_ELIGIBILITY' in enhanced_info:
            enhanced_metadata['eligibility'] = enhanced_info['ENHANCED_ELIGIBILITY']
            
        return enhanced_metadata, relevance_score, enhanced_info
        
    except Exception as e:
        st.error(f"Error enhancing scheme with Gemini: {str(e)}")
        return scheme_metadata, 5, None



def search_schemes_with_fallback(query, k=5, relevance_threshold=3.0):
    """Search for schemes in vector DB first, then web search if not found"""
    if st.session_state.vector_db is None:
        st.error("Database not initialized. Please refresh the page.")
        return [], None
    try:
        # Step 1: Search vector database
        results = st.session_state.vector_db.similarity_search(query, k=k)
        
        # Step 2: Enhance each result with Gemini LLM
        enhanced_results = []
        
        if results:
            with st.spinner(f"ðŸ¤– Enhancing {len(results)} schemes with AI..."):
                progress_bar = st.progress(0)
                
                for i, result in enumerate(results):
                    # Update progress
                    progress_bar.progress((i + 1) / len(results))
                    
                    # Enhance scheme information using Gemini
                    enhanced_metadata, relevance_score, enhanced_info = enhance_scheme_with_gemini(
                        query, result.metadata
                    )
                    
                    # Only include results above threshold
                    if relevance_score >= relevance_threshold:
                        # Create enhanced result object
                       # Store in metadata instead of as attributes
                        result.metadata['relevance_score'] = relevance_score
                        result.metadata['enhanced_info'] = enhanced_info
                        enhanced_results.append(result)
                
                progress_bar.empty()
        
        # Step 3: If no good results found in vector DB, search web
        web_results = None
        if not enhanced_results:
            st.info("ðŸŒ No relevant schemes found in local database. Searching the web for you...")
            with st.spinner("ðŸ” Searching web for government schemes..."):
                web_results = search_web_for_schemes(query)
        
        # Step 4: Sort by relevance score
        if enhanced_results:
            enhanced_results.sort(key=lambda x: x.metadata.get('relevance_score', 0), reverse=True)

        
        return enhanced_results, web_results
        
    except Exception as e:
        st.error(f"Error in search process: {str(e)}")
        return [], None

def conversational_ai_response(user_message, context_history=[]):
    """Generate conversational AI responses"""
    gemini_model = st.session_state.get('gemini_model')
    if not gemini_model:
        return "Sorry, AI assistant is not available right now."
    
    try:
        # Build context from previous conversation
        context = "\n".join([f"User: {msg['user']}\nAI: {msg['ai']}" for msg in context_history[-3:]])  # Last 3 exchanges
        
        conversation_prompt = f"""
        You are a helpful government schemes advisor for Indian citizens. You should be conversational, friendly, and informative.
        
        Previous conversation context:
        {context}
        
        Current user message: "{user_message}"
        
        Instructions:
        1. Be conversational and helpful, like talking to a friend
        2. Ask follow-up questions to better understand their needs
        3. Provide specific, actionable information about government schemes
        4. If they ask about specific schemes, provide detailed information
        5. If they need clarification on eligibility, benefits, or application process, explain clearly
        6. Suggest related schemes they might be interested in
        7. Always maintain a helpful and encouraging tone
        8. If you don't have specific information, acknowledge it and suggest where they can find accurate details
        
        Respond naturally and conversationally. Don't use formal language or bullet points unless specifically needed for clarity.
        """
        
        response = gemini_model.generate_content(conversation_prompt)
        return response.text
        
    except Exception as e:
        return f"Sorry, I encountered an error: {str(e)}. Please try again."

def record_audio():
    """Record audio from microphone"""
    recognizer = sr.Recognizer()
    
    try:
        with sr.Microphone() as source:
            st.info("ðŸŽ¤ Listening... Please speak your query now!")
            recognizer.adjust_for_ambient_noise(source, duration=1)
            audio = recognizer.listen(source, timeout=30, phrase_time_limit=30)
        
        # Convert speech to text
        query = recognizer.recognize_google(audio)
        return query
    except sr.WaitTimeoutError:
        st.error("â° Timeout: No speech detected")
        return None
    except sr.UnknownValueError:
        st.error("âŒ Sorry, could not understand the audio")
        return None
    except sr.RequestError as e:
        st.error(f"âŒ Could not request results from speech service: {e}")
        return None
    except Exception as e:
        st.error(f"âŒ An error occurred: {e}")
        return None

def display_scheme_card(scheme_data, show_enhanced=True):
    """Display a scheme in a card format with enhanced information"""
    relevance_score = scheme_data.metadata.get('relevance_score', 5)
    enhanced_info = scheme_data.metadata.get('enhanced_info', {})
    
    # Color coding based on relevance
    if relevance_score >= 8:
        score_color = "#10b981"  # Green
        match_text = "Excellent Match"
    elif relevance_score >= 6:
        score_color = "#f59e0b"  # Yellow
        match_text = "Good Match"
    else:
        score_color = "#ef4444"  # Red
        match_text = "Partial Match"
    
    with st.container():
        # Main scheme card
        st.markdown(f"""
        <div class="scheme-card">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem;">
                <div class="scheme-name">{scheme_data.metadata['name']}</div>
                <div class="relevance-score" style="background-color: {score_color};">
                    ðŸŽ¯ {relevance_score}/10 - {match_text}
                </div>
            </div>
            <div class="scheme-details"><strong>Type:</strong> {scheme_data.metadata['type']} Scheme</div>
            <div class="scheme-details"><strong>State:</strong> {scheme_data.metadata['state']}</div>
            <div class="scheme-details"><strong>Enhanced Description:</strong> {scheme_data.metadata['description']}</div>
            <div class="scheme-details"><strong>Enhanced Eligibility:</strong> {scheme_data.metadata['eligibility']}</div>
        </div>
        """, unsafe_allow_html=True)
        
        # Enhanced information sections
        if enhanced_info and show_enhanced:
            col1, col2 = st.columns(2)
            
            with col1:
                if 'APPLICATION_PROCESS' in enhanced_info:
                    with st.expander("ðŸ“ Application Process", expanded=False):
                        st.markdown(enhanced_info['APPLICATION_PROCESS'])
                
                if 'REQUIRED_DOCUMENTS' in enhanced_info:
                    with st.expander("ðŸ“„ Required Documents", expanded=False):
                        st.markdown(enhanced_info['REQUIRED_DOCUMENTS'])
                
                if 'BENEFITS' in enhanced_info:
                    with st.expander("ðŸ’° Benefits & Amounts", expanded=False):
                        st.markdown(enhanced_info['BENEFITS'])
            
            with col2:
                if 'TIMELINE' in enhanced_info:
                    with st.expander("â° Timeline & Deadlines", expanded=False):
                        st.markdown(enhanced_info['TIMELINE'])
                
                if 'CONTACT_INFO' in enhanced_info:
                    with st.expander("ðŸ“ž Contact Information", expanded=False):
                        st.markdown(enhanced_info['CONTACT_INFO'])
                
                if 'TIPS' in enhanced_info:
                    with st.expander("ðŸ’¡ Application Tips", expanded=False):
                        st.markdown(enhanced_info['TIPS'])

# Initialize session state
if 'vector_db' not in st.session_state:
    with st.spinner("ðŸ”„ Initializing database... Please wait."):
        try:
            st.session_state.vector_db = initialize_vector_db(schemes)
        except Exception as e:
            st.error(f"Error initializing database: {str(e)}")
            st.session_state.vector_db = None

if 'gemini_model' not in st.session_state:
    with st.spinner("ðŸ¤– Initializing AI assistant..."):
        st.session_state.gemini_model = configure_gemini()

# Initialize conversation history
if 'conversation_history' not in st.session_state:
    st.session_state.conversation_history = []

# Initialize favorites
if 'favorites' not in st.session_state:
    st.session_state.favorites = []

# Main header
st.markdown("""
<div class="main-header">
    <h1>ðŸ›ï¸ Citizen Compass</h1>
    <p>AI-Powered scheme discovery with personalized recommendations</p>
    <p style="font-size: 0.9em; opacity: 0.9;">ðŸ¤– Enhanced with Google Gemini AI & Web Search</p>
</div>
""", unsafe_allow_html=True)
# ...existing code...
st.markdown("""
<style>
    body, .stApp {
        background-color: #A4C3B2 !important;
        color: #f3f4f6 !important;
    }
    .main-header {
        text-align: center;
        background: linear-gradient(90deg, #1e3a8a, #3b82f6);
        color: white;
        padding: 1rem;
        border-radius: 10px;
        margin-bottom: 2rem;
    }
    /* Sidebar background color */
    section[data-testid="stSidebar"] {
        background-color: #6B9080 !important;  /* Change this to your desired color */
        color: #f3f4f6 !important;
    }
    /* Optional: Sidebar header and widget color tweaks */
    .sidebar-content {
        color: #f3f4f6 !important;
    }
    .scheme-card {
        background: #23272f;
        border-left: 4px solid #3b82f6;
        padding: 1rem;
        margin: 1rem 0;
        border-radius: 5px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        color: #f3f4f6;
    }
    .scheme-name {
        font-weight: bold;
        color: #60a5fa;
        font-size: 1.2em;
        margin-bottom: 0.5rem;
    }
    .scheme-details {
        color: #d1d5db;
        margin: 0.3rem 0;
    }
    .ai-recommendation {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        padding: 1rem;
        border-radius: 10px;
        margin: 1rem 0;
        box-shadow: 0 4px 8px rgba(0,0,0,0.1);
    }
    .ai-title {
        font-weight: bold;
        font-size: 1.1em;
        margin-bottom: 0.5rem;
        display: flex;
        align-items: center;
    }
    .relevance-score {
        background: #10b981;
        color: white;
        padding: 0.2rem 0.5rem;
        border-radius: 15px;
        font-size: 0.8em;
        font-weight: bold;
    }
    .chat-message {
        padding: 1rem;
        margin: 0.5rem 0;
        border-radius: 10px;
        max-width: 80%;
        color: #f3f4f6;
    }
    .user-message {
        background: #1e293b;
        margin-left: auto;
        border-left: 4px solid #2196f3;
    }
    .ai-message {
        background: #312e81;
        margin-right: auto;
        border-left: 4px solid #9c27b0;
    }
    .web-search-result {
        background: #23272f;
        border-left: 4px solid #ffc107;
        padding: 1rem;
        margin: 1rem 0;
        border-radius: 5px;
        color: #f3f4f6;
    }
    .conversation-container {
        max-height: 500px;
        overflow-y: auto;
        border: 1px solid #374151;
        border-radius: 10px;
        padding: 1rem;
        background: #181a1b;
        color: #f3f4f6;
    }
</style>
""", unsafe_allow_html=True)
# ...existing code...
# Create tabs for different sections
tab1, tab2, tab3, tab4 = st.tabs(["ðŸ” Search Schemes", "ðŸ’¬ Chat with AI", "â­ Favorites", "ðŸ“Š Analytics"])

with tab1:
    # Sidebar
    with st.sidebar:
        st.header("ðŸ“Š Search Options")
        
        # AI Status
        if st.session_state.get('gemini_model'):
            st.success("ðŸ¤– AI Assistant: Ready")
        else:
            st.error("ðŸ¤– AI Assistant: Unavailable")
        
        # Search method selection
        search_method = st.radio("Choose search method:", ["Text Input", "Voice Input"])
        
        # Number of results
        num_results = st.slider("Number of results", min_value=1, max_value=10, value=5)
        
        # Relevance threshold
        relevance_threshold = st.slider("Minimum relevance score", min_value=1.0, max_value=10.0, value=3.0, step=0.5)
        
        # AI Analysis toggle
        enable_ai_analysis = st.checkbox("ðŸ¤– Enable AI Analysis", value=True)
        
        # Enable web search
        enable_web_search = st.checkbox("ðŸŒ Enable Web Search Fallback", value=True)
        
        # Filter options
        st.subheader("ðŸ” Filters")
        
        # In your sidebar
        language_options = [f"{info['flag']} {info['native']}" for key, info in SUPPORTED_LANGUAGES.items()]
        language_keys = list(SUPPORTED_LANGUAGES.keys())
        selected_idx = st.sidebar.selectbox("ðŸŒ Language / à¤­à¤¾à¤·à¤¾ / Ø§Ø±Ø¯Ùˆ", range(len(language_options)), format_func=lambda x: language_options[x])
        selected_language = language_keys[selected_idx]
        st.session_state.selected_language = selected_language

        # State filter
        all_states = sorted(set([scheme['state'] for scheme in schemes]))
        selected_states = st.multiselect("Select States", all_states)
        
        # Scheme type filter
        scheme_types = st.multiselect("Scheme Type", ["Central", "State"])
        
        st.markdown("---")
        st.markdown("### ðŸ“ˆ Statistics")
        st.metric("Total Schemes", len(schemes))
        st.metric("States Covered", len(all_states))
        st.metric("Conversations", len(st.session_state.conversation_history))
        
        # Quick examples
        st.markdown("---")
        st.markdown("### ðŸ’¡ Example Queries")
        example_queries = [
            "Health insurance for poor families",
            "Education scholarship for girls",
            "Farmer crop insurance",
            "Old age pension scheme",
            "Housing loan subsidy",
            "Skill development training",
            "Maternity benefits"
        ]
        
        for example in example_queries:
            if st.button(f"ðŸ“ {example}", key=f"example_{example}", use_container_width=True):
                st.session_state.search_query = example

    # Main search area
    col1, col2 = st.columns([3, 1])

    with col1:
        if search_method == "Text Input":
            # Text input search
            query = st.text_input(
                "ðŸ” Enter your query:",
                placeholder="e.g., health insurance for poor families in Bihar",
                value=st.session_state.get('search_query', ''),
                help="Be specific about your needs, location, and circumstances for better AI recommendations"
            )
            # After getting 'query' from input or text area
            query_in_english = translate_text(query, 'en', source_language=selected_language)
            search_button = st.button("ðŸ” Search Schemes", type="primary", use_container_width=True)
            
        else:
            # Voice input search
            st.write("ðŸŽ¤ **Voice Search**")
            if st.button("ðŸŽ™ï¸ Start Recording", type="primary", use_container_width=True):
                with st.spinner("Recording..."):
                    query = record_audio()
                    if query:
                        # Translate recognized text to selected language
                        translated_query = translate_text(query, selected_language, source_language='en')
                        st.success(f"Recognized: {translated_query}")
                        st.session_state.voice_query = translated_query

            # Editable recognized query
            query = st.text_area(
                "Recognized Query (edit if needed):",
                value=st.session_state.get('voice_query', ''),
                disabled=False,
                key="editable_voice_query",
                help="You can edit the recognized text before searching"
            )
            search_button = st.button("ðŸ” Search with Voice Query", type="primary", use_container_width=True) if query else False

    with col2:
        # Quick stats or info
        st.info("ðŸ’¡ **AI Tips:**\n\n- Mention your age, state, and income\n- Specify category (health, education, etc.)\n- Include family situation\n- Ask about eligibility criteria")

    # Search and display results
    if search_button and query:
        st.markdown("### ðŸ” Search Results")
        
        # Perform search with fallback
        # Combine user context with query for better search
        user_data = st.session_state.get('user_data', {})
        context_parts = []
        if user_data.get('gender'):
            context_parts.append(f"Gender: {user_data['gender']}")
        if user_data.get('age_category'):
            context_parts.append(f"Age: {user_data['age_category']}")
        if user_data.get('state'):
            context_parts.append(f"State: {user_data['state']}")
        if user_data.get('district'):
            context_parts.append(f"District: {user_data['district']}")
        if user_data.get('voice_text'):
            context_parts.append(f"Voice Input: {user_data['voice_text']}")

        context_text = ". ".join(context_parts)
        full_query = f"{context_text}. {query_in_english}" if context_text else query_in_english

        results, web_results = search_schemes_with_fallback(full_query, num_results, relevance_threshold)

        
        if results:
            # Filter results based on sidebar selections
            filtered_results = results
            
            if selected_states:
                filtered_results = [r for r in filtered_results if r.metadata['state'] in selected_states]
            
            if scheme_types:
                filtered_results = [r for r in filtered_results if r.metadata['type'] in scheme_types]
            
            st.success(f"âœ… Found and enhanced {len(filtered_results)} relevant scheme(s) from database")
            
            if filtered_results:
                # Display enhanced results
                for i, result in enumerate(filtered_results, 1):
                    st.markdown(f"## ðŸ“‹ Result {i}")
                    
                    col_main, col_actions = st.columns([5, 1])
                    
                    with col_main:
                        display_scheme_card(result, show_enhanced=enable_ai_analysis)
                    
                    with col_actions:
                        st.markdown("<br>", unsafe_allow_html=True)
                        
                        # Add to favorites
                        if st.button(f"â­", key=f"fav_{i}", help="Add to Favorites"):
                            fav_data = result.metadata.copy()
                            fav_data['relevance_score'] = getattr(result, 'relevance_score', 5)
                            fav_data['enhanced_info'] = getattr(result, 'enhanced_info', {})
                            st.session_state.favorites.append(fav_data)
                            st.success("Added to favorites!")
                    
                    st.markdown("---")
            else:
                st.warning("âš ï¸ No schemes match your selected filters. Try adjusting the filters.")
                
        elif web_results and enable_web_search:
            # Display web search results
            st.markdown("""
            <div class="web-search-result">
                <h3>ðŸŒ Web Search Results</h3>
                <p><em>The following information was found from web sources. Please verify from official government websites.</em></p>
            </div>
            """, unsafe_allow_html=True)
            
            st.markdown(web_results)
            
            # Add option to save web results
            if st.button("ðŸ’¾ Save this information to favorites"):
                web_fav = {
                    'name': f"Web Search: {query}",
                    'type': 'Web Search',
                    'state': 'Multiple',
                    'description': web_results[:500] + "...",
                    'eligibility': 'See full details',
                    'source': 'web_search',
                    'query': query,
                    'timestamp': datetime.now().isoformat()
                }
                st.session_state.favorites.append(web_fav)
                st.success("Web search results saved to favorites!")
        else:
            st.warning("âŒ No relevant schemes found. Try rephrasing your query or using different keywords.")

with tab2:
    st.header("ðŸ’¬ Chat with AI Assistant")
    st.markdown("Ask me anything about government schemes! I'm here to help you understand eligibility, application processes, and find the right schemes for you.")
    
    # Display conversation history
    if st.session_state.conversation_history:
        st.subheader("ðŸ“ Conversation History")
        
        with st.container():
                        
            for i, chat in enumerate(st.session_state.conversation_history):
                # User message
                st.markdown(
                    f'<div class="chat-message user-message"><strong>You:</strong> {chat["user"]}</div>',
                    unsafe_allow_html=True
                )
                                
                # AI message
                st.markdown(f"""
                <div class="chat-message ai-message">
                    <strong>ðŸ¤– AI Assistant:</strong> {chat['ai']}
                """, unsafe_allow_html=True)
            
            st.markdown('</div>', unsafe_allow_html=True)

     # --- FIX: Set chat_input before widget is created ---
    if 'pending_voice_query' in st.session_state:
        st.session_state.chat_input = st.session_state['pending_voice_query']
        del st.session_state['pending_voice_query']
        st.rerun()

    # Chat input
    col_chat, col_voice = st.columns([4, 1])

    with col_chat:
        default_chat_input = ""
        if 'pending_voice_query' in st.session_state:
            default_chat_input = st.session_state['pending_voice_query']
            del st.session_state['pending_voice_query']

        chat_query = st.text_input(
            get_ui_text('chat_placeholder', selected_language),
            key="chat_input",
            value=default_chat_input
    )
    
    with col_voice:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button(get_ui_text('voice_button', selected_language)):
            voice_query =  multilingual_speech_recognition(language=selected_language)
            if voice_query:
                st.session_state['pending_voice_query'] = voice_query
                st.rerun()


    col_ask, col_clear = st.columns([3, 1])
    
    with col_ask:
        if st.button("ðŸ’¬ Ask AI", type="primary", use_container_width=True) and chat_query:
            with st.spinner("ðŸ¤– AI is thinking..."):
                ai_response = conversational_ai_response(chat_query, st.session_state.conversation_history)
                translated_response = translate_text(ai_response, selected_language)
                st.markdown(translated_response)
                
                # Add to conversation history
                st.session_state.conversation_history.append({
                    'user': chat_query,
                    'ai': ai_response,
                    'timestamp': datetime.now().isoformat()
                })
                
                # Clear the input
               # st.session_state.chat_input = ""
                st.rerun()
    
    with col_clear:
        if st.button("ðŸ—‘ï¸ Clear Chat", use_container_width=True):
            st.session_state.conversation_history = []
            st.rerun()
    
    # Quick question buttons
    st.subheader("ðŸš€ Quick Questions")
    quick_questions = [
        "How do I check if I'm eligible for a scheme?",
        "What documents are commonly needed for government schemes?",
        "Tell me about health schemes for families below poverty line",
        "What education schemes are available for girl children?",
        "How can farmers get financial assistance?",
        "What schemes are available for senior citizens?",
        "How do I apply for schemes online?",
        "What is the typical processing time for applications?"
    ]
    
    cols = st.columns(2)
    for i, question in enumerate(quick_questions):
        with cols[i % 2]:
            if st.button(f"â“ {question}", key=f"quick_q_{i}", use_container_width=True):
                with st.spinner("ðŸ¤– AI is thinking..."):
                    ai_response = conversational_ai_response(question, st.session_state.conversation_history)
                    
                    st.session_state.conversation_history.append({
                        'user': question,
                        'ai': ai_response,
                        'timestamp': datetime.now().isoformat()
                    })
                    st.rerun()

with tab3:
    st.header("â­ Your Favorites")
    
    if st.session_state.favorites:
        # Summary stats
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Favorites", len(st.session_state.favorites))
        with col2:
            db_favs = len([f for f in st.session_state.favorites if f.get('source') != 'web_search'])
            st.metric("Database Schemes", db_favs)
        with col3:
            web_favs = len([f for f in st.session_state.favorites if f.get('source') == 'web_search'])
            st.metric("Web Results", web_favs)
        
        st.markdown("---")
        
        # Display favorites
        for i, fav in enumerate(st.session_state.favorites):
            with st.expander(f"â­ {fav['name']}" + (f" (Score: {fav.get('relevance_score', 'N/A')}/10)" if fav.get('relevance_score') else "")):
                col_info, col_actions = st.columns([4, 1])
                
                with col_info:
                    st.write(f"**Type:** {fav['type']}")
                    st.write(f"**State:** {fav['state']}")
                    
                    if fav.get('source') == 'web_search':
                        st.write(f"**Original Query:** {fav.get('query', 'N/A')}")
                        st.write(f"**Saved on:** {fav.get('timestamp', 'N/A')[:10]}")
                        st.markdown("**Information:**")
                        st.markdown(fav['description'])
                    else:
                        st.write(f"**Description:** {fav['description']}")
                        st.write(f"**Eligibility:** {fav['eligibility']}")
                        
                        # Show enhanced info if available
                        if fav.get('enhanced_info'):
                            enhanced_info = fav['enhanced_info']
                            
                            if enhanced_info.get('BENEFITS'):
                                with st.expander("ðŸ’° Benefits", expanded=False):
                                    st.markdown(enhanced_info['BENEFITS'])
                            
                            if enhanced_info.get('APPLICATION_PROCESS'):
                                with st.expander("ðŸ“ How to Apply", expanded=False):
                                    st.markdown(enhanced_info['APPLICATION_PROCESS'])
                
                with col_actions:
                    if st.button(f"ðŸ—‘ï¸", key=f"remove_fav_{i}", help="Remove from favorites"):
                        st.session_state.favorites.pop(i)
                        st.rerun()
                    
                    if st.button(f"ðŸ’¬", key=f"ask_about_fav_{i}", help="Ask AI about this scheme"):
                        question = f"Tell me more about {fav['name']} scheme and how I can apply for it."
                        with st.spinner("ðŸ¤– AI is thinking..."):
                            ai_response = conversational_ai_response(question, st.session_state.conversation_history)
                            
                            st.session_state.conversation_history.append({
                                'user': question,
                                'ai': ai_response,
                                'timestamp': datetime.now().isoformat()
                            })
                            st.success("Added to chat! Check the Chat tab.")
        
        # Export favorites
        st.markdown("---")
        st.subheader("ðŸ“¥ Export Favorites")
        
        col_export1, col_export2 = st.columns(2)
        
        with col_export1:
            if st.button("ðŸ“„ Export as CSV", use_container_width=True):
                df_data = []
                for fav in st.session_state.favorites:
                    df_data.append({
                        'Scheme Name': fav['name'],
                        'Type': fav['type'],
                        'State': fav['state'],
                        'Description': fav['description'],
                        'Eligibility': fav.get('eligibility', 'N/A'),
                        'Relevance Score': fav.get('relevance_score', 'N/A'),
                        'Source': fav.get('source', 'database'),
                        'Saved Date': fav.get('timestamp', 'N/A')[:10] if fav.get('timestamp') else 'N/A'
                    })
                
                df = pd.DataFrame(df_data)
                csv = df.to_csv(index=False)
                st.download_button(
                    "ðŸ“„ Download CSV",
                    csv,
                    f"my_favorite_schemes_{datetime.now().strftime('%Y%m%d')}.csv",
                    "text/csv",
                    use_container_width=True
                )
        
        with col_export2:
            if st.button("ðŸ“‹ Generate Report", use_container_width=True):
                report = f"""# My Government Schemes Report
**Generated on:** {datetime.now().strftime('%Y-%m-%d %H:%M')}
**Total Favorites:** {len(st.session_state.favorites)}

## Saved Schemes:

"""
                for i, fav in enumerate(st.session_state.favorites, 1):
                    report += f"""
### {i}. {fav['name']}
- **Type:** {fav['type']}
- **State:** {fav['state']}
- **Description:** {fav['description']}
- **Eligibility:** {fav.get('eligibility', 'N/A')}
- **Relevance Score:** {fav.get('relevance_score', 'N/A')}/10

---
"""
                
                st.download_button(
                    "ðŸ“‹ Download Report",
                    report,
                    f"schemes_report_{datetime.now().strftime('%Y%m%d')}.md",
                    "text/markdown",
                    use_container_width=True
                )
    else:
        st.info("ðŸŒŸ No favorites yet! Search for schemes and add them to favorites to see them here.")
        if st.button("ðŸ” Go to Search", type="primary"):
            st.switch_page("tab1")

with tab4:
    st.header("ðŸ“Š Analytics & Insights")
    
    # Usage statistics
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric("ðŸ” Total Searches", len([h for h in st.session_state.conversation_history if '?' in h.get('user', '')]))
    
    with col2:
        st.metric("ðŸ’¬ Chat Messages", len(st.session_state.conversation_history))
    
    with col3:
        st.metric("â­ Favorites", len(st.session_state.favorites))
    
    with col4:
        web_searches = len([f for f in st.session_state.favorites if f.get('source') == 'web_search'])
        st.metric("ðŸŒ Web Searches", web_searches)
    
    if st.session_state.conversation_history:
        st.markdown("---")
        st.subheader("ðŸ“ˆ Recent Activity")
        
        # Show recent conversations
        recent_chats = st.session_state.conversation_history[-5:]  # Last 5 conversations
        
        for chat in reversed(recent_chats):
            with st.expander(f"ðŸ•’ {chat.get('timestamp', 'Unknown time')[:16]} - {chat['user'][:50]}..."):
                st.markdown(f"**Question:** {chat['user']}")
                st.markdown(f"**Response:** {chat['ai'][:200]}...")
    
    if st.session_state.favorites:
        st.markdown("---")
        st.subheader("ðŸ† Top Scheme Categories")
        
        # Analyze favorite schemes
        scheme_types = {}
        states = {}
        
        for fav in st.session_state.favorites:
            scheme_type = fav.get('type', 'Unknown')
            state = fav.get('state', 'Unknown')
            
            scheme_types[scheme_type] = scheme_types.get(scheme_type, 0) + 1
            states[state] = states.get(state, 0) + 1
        
        col_type, col_state = st.columns(2)
        
        with col_type:
            st.markdown("**Scheme Types:**")
            for scheme_type, count in sorted(scheme_types.items(), key=lambda x: x[1], reverse=True):
                st.write(f"â€¢ {scheme_type}: {count}")
        
        with col_state:
            st.markdown("**States:**")
            for state, count in sorted(states.items(), key=lambda x: x[1], reverse=True):
                st.write(f"â€¢ {state}: {count}")
    
    # AI Recommendations based on usage
    if st.session_state.conversation_history or st.session_state.favorites:
        st.markdown("---")
        st.subheader("ðŸ¤– AI Recommendations")
        
        if st.button("ðŸ”® Get Personalized Recommendations"):
            with st.spinner("ðŸ¤– Analyzing your usage pattern..."):
                # Analyze user's interests based on conversation and favorites
                user_interests = []
                
                # Analyze conversation history
                for chat in st.session_state.conversation_history:
                    user_interests.append(chat['user'])
                
                # Analyze favorites
                for fav in st.session_state.favorites:
                    user_interests.append(f"{fav['name']} - {fav.get('description', '')}")
                
                interests_text = "\n".join(user_interests[-10:])  # Last 10 interactions
                
                recommendation_prompt = f"""
                Based on the user's interaction history with government schemes, provide personalized recommendations:
                
                User's Recent Interests:
                {interests_text}
                
                Please provide:
                1. 3-5 additional government schemes they might be interested in
                2. Suggestions for improving their application success
                3. Important deadlines or updates they should know about
                4. Tips for maximizing benefits from schemes
                
                Be conversational and helpful. Focus on actionable advice.
                """
                
                try:
                    gemini_model = st.session_state.get('gemini_model')
                    if gemini_model:
                        response = gemini_model.generate_content(recommendation_prompt)
                        
                        st.markdown("""
                        <div class="ai-recommendation">
                            <div class="ai-title">ðŸ¤– Personalized Recommendations</div>
                        </div>
                        """, unsafe_allow_html=True)
                        
                        st.markdown(response.text)
                    else:
                        st.error("AI assistant not available for recommendations.")
                
                except Exception as e:
                    st.error(f"Error generating recommendations: {str(e)}")

# Footer with additional features
st.markdown("---")

# Feedback section
with st.expander("ðŸ’­ Feedback & Support", expanded=False):
    st.subheader("How are we doing?")
    
    col_feedback1, col_feedback2 = st.columns(2)
    
    with col_feedback1:
        satisfaction = st.selectbox(
            "How satisfied are you with the AI assistant?",
            ["Very Satisfied", "Satisfied", "Neutral", "Unsatisfied", "Very Unsatisfied"]
        )
        
        usefulness = st.selectbox(
            "How useful were the scheme recommendations?",
            ["Very Useful", "Useful", "Somewhat Useful", "Not Very Useful", "Not Useful At All"]
        )
    
    with col_feedback2:
        feedback_text = st.text_area(
            "Any suggestions or issues?",
            placeholder="Tell us how we can improve..."
        )
        
        if st.button("ðŸ“¤ Submit Feedback"):
            # Here you could save feedback to a database or send via email
            st.success("Thank you for your feedback! We'll use it to improve the system.")

# Quick actions footer
st.markdown("---")
col_footer1, col_footer2, col_footer3, col_footer4 = st.columns(4)

with col_footer1:
    if st.button("ðŸ”„ Reset Everything", help="Clear all data and start fresh"):
        for key in list(st.session_state.keys()):
            if key not in ['vector_db', 'gemini_model']:  # Keep these cached resources
                del st.session_state[key]
        st.success("All data cleared! Refresh to continue.")

with col_footer2:
    if st.button("ðŸ’¾ Export All Data", help="Download all your data"):
        export_data = {
            'conversation_history': st.session_state.get('conversation_history', []),
            'favorites': st.session_state.get('favorites', []),
            'export_timestamp': datetime.now().isoformat()
        }
        
        json_data = json.dumps(export_data, indent=2)
        st.download_button(
            "ðŸ“„ Download JSON",
            json_data,
            f"my_schemes_data_{datetime.now().strftime('%Y%m%d')}.json",
            "application/json"
        )

with col_footer3:
    if st.button("ðŸ“š User Guide", help="Learn how to use this app"):
        with st.expander("ðŸ“š How to Use This App", expanded=True):
            st.markdown("""
            ## ðŸš€ Getting Started
            
            ### 1. Search for Schemes
            - Use the **Search Schemes** tab to find government schemes
            - Try both text and voice input
            - Be specific about your location, age, and needs
            
            ### 2. Chat with AI
            - Ask questions about schemes, eligibility, applications
            - Have natural conversations - ask follow-up questions
            - Use quick question buttons for common queries
            
            ### 3. Manage Favorites
            - Save interesting schemes for later reference
            - Export your favorites as CSV or reports
            - Get detailed information about saved schemes
            
            ### 4. Track Your Progress
            - Check analytics to see your usage patterns
            - Get personalized recommendations
            - Review conversation history
            
            ## ðŸ’¡ Tips for Better Results
            - Mention your state/location
            - Include your age group or family situation
            - Ask specific questions about eligibility
            - Use voice input for hands-free operation
            """)

with col_footer4:
    if st.button("ðŸ†˜ Emergency Help", help="Quick access to important contacts"):
        with st.expander("ðŸ†˜ Important Contacts", expanded=True):
            st.markdown("""
            ## ðŸ“ž Emergency Helplines
            
            **Government Schemes Helpline:** 1800-XXX-XXXX
            
            **Digital India Helpline:** 1800-233-7011
            
            **PM-JAY Helpline:** 14555
            
            **Pension Schemes:** 1800-110-001
            
            ## ðŸŒ Important Websites
            
            - **MyGov:** https://www.mygov.in/
            - **Digital India:** https://digitalindia.gov.in/
            - **PM Portal:** https://www.pmindia.gov.in/
            - **State Portals:** Check your state government website
            
            ## âš ï¸ Important Notes
            - Always verify information from official sources
            - Beware of fake schemes and fraud
            - Never pay money to apply for government schemes
            """)

# Final footer
st.markdown("""
<div style="text-align: center; color: #6b7280; padding: 1rem; margin-top: 2rem; border-top: 1px solid #e5e7eb;">
    <p>ðŸ›ï¸ <strong>Citizen Compass</strong> | Enhanced with ðŸ¤– Google Gemini AI</p>
    <p>Helping citizens find and understand government schemes with AI-powered insights</p>
    <p style="font-size: 0.8em; opacity: 0.7;">Built with â¤ï¸ using Streamlit & Google Gemini | Version 2.0 with Web Search</p>
</div>
""", unsafe_allow_html=True)

