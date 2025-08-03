from flask import Flask, render_template, request, redirect, url_for, session
import requests
import os
import json
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

# Load keys and API hosts from .env
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY")
TRIPADVISOR_API_HOST = os.getenv("TRIPADVISOR_API_HOST")
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")  # Use standard YouTube Data API v3
USERS_FILE = 'users.json'

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "default_secret_key")


@app.route('/')
def index():
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        name = request.form.get('name')
        password = request.form.get('password')
        user_email = request.form.get('email')

        if os.path.exists(USERS_FILE):
            with open(USERS_FILE, 'r') as f:
                users = json.load(f)

            for email, user in users.items():
                if user['name'] == name and user['password'] == password:
                    session['user_email'] = email
                    return redirect(url_for('dashboard'))

        error = "Invalid username or password."
        return render_template('login.html', error=error)

    return render_template('login.html')


@app.route('/dashboard')
def dashboard():
    if 'user_email' not in session:
        return redirect(url_for('login'))

    user_email = session['user_email']
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, 'r') as f:
            users = json.load(f)

        user = users.get(user_email)
    if user:
        # Compute next date
        location_id = '304554'  # Nairobi
        interests = user.get('likes', '').split(',')

        # Fetch restaurants siggestions
        tripadvisor_data = fetch_tripadvisor_data(location_id, interests)
        restaurants = tripadvisor_data.get('data', {}).get('data', [])[:6] if tripadvisor_data else []

        # Pass data to template
        return render_template(
            'dashboard.html',
            user=user,
            restaurants=restaurants,
        )
    
    if not user:
        return redirect(url_for('login'))

    last_date = user.get('last_date')
    frequency = int(user.get('frequency', 7))
    if last_date:
        last_date = datetime.fromisoformat(last_date)
    else:
        last_date = datetime.now()

        next_date = last_date + timedelta(days=frequency)
        user['next_date'] = next_date.strftime('%Y-%m-%d')
        
            # Fetch interests and generate suggestions
        interests = user.get('likes', '').split(',')
        suggestions = generate_suggestions(interests) if interests else ["No interests provided."]

            # Fetch restaurants
        location_id = '304554'  # Nairobi
        tripadvisor_data = fetch_tripadvisor_data(location_id)
        restaurants = tripadvisor_data.get('data', {}).get('data', [])[:6] if tripadvisor_data else []

            # Fetch YouTube videos based on interests
        youtube_videos = fetch_youtube_videos(interests)

    return render_template(
                'dashboard.html',
                user=user,
                suggestions=suggestions,
                restaurants=restaurants,
                youtube_videos=youtube_videos
            )

    return redirect(url_for('login'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name')
        password = request.form.get('password')
        email = request.form.get('email')
        likes = request.form.get('likes', '')
        frequency = request.form.get('frequency', '7')

        if name and email:
            save_user(email, name, password, likes, frequency)
            return render_template('success.html', name=name)

    return render_template('register.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


def fetch_tripadvisor_data(location_id, interests):
    suggestions = []
    for interest in interests:
        url = f'https://{TRIPADVISOR_API_HOST}/api/v1/restaurant/searchRestaurants?locationId={location_id}&keyword={interest.strip()}'
        headers = {
            'x-rapidapi-host': TRIPADVISOR_API_HOST,
            'x-rapidapi-key': RAPIDAPI_KEY
        }
        response = requests.get(url, headers=headers)
        if response.ok:
            data = response.json()
            for restaurant in data.get('data', {}).get('data', []):
                suggestions.append({
                    'name': restaurant.get('name'),
                    'address': restaurant.get('address'),
                    'rating': restaurant.get('rating'),
                    'url': restaurant.get('web_url')
                })
    
    return {'data': {'data': suggestions}}

def download_image(image_url, save_path):
    response = requests.get(image_url)
    if response.ok:
        with open(save_path, 'wb') as f:
            f.write(response.content)


def fetch_youtube_videos(interests, location="Nairobi"):
    videos = []
    for interest in interests:
        query = f"{interest.strip()} date ideas in {location}"
        url = (
            f"https://www.googleapis.com/youtube/v3/search?part=snippet&q={query}"
            f"&key={YOUTUBE_API_KEY}&maxResults=3&type=video"
        )
        try:
            response = requests.get(url)
            if response.ok:
                data = response.json()
                for item in data.get('items', []):
                    video_id = item['id']['videoId']
                    title = item['snippet']['title']
                    thumbnail = item['snippet']['thumbnails']['medium']['url']
                    videos.append({
                        'title': title,
                        'url': f"https://www.youtube.com/watch?v={video_id}",
                        'thumbnail': thumbnail
                    })
        except Exception as e:
            print("YouTube fetch error:", e)
    return videos


def fetch_airbnb_suggestions(interests, location="Nairobi"):
    suggestions = []
    for interest in interests:
        query = f"{interest.strip()} experiences in {location}"
        url = f"https://api.airbnb.com/v2/search_results?client_id=YOUR_AIRBNB_API_KEY&query={query}"
        try:
            response = requests.get(url)
            if response.ok:
                data = response.json()
                for item in data.get('search_results', []):
                    suggestions.append({
                        'title': item['listing']['name'],
                        'url': item['listing']['picture_url'],
                        'price': item['pricing_quote']['rate']['amount']
                    })
        except Exception as e:
            print("Airbnb fetch error:", e)
    return suggestions


def generate_suggestions(interests, location="Nairobi"):
    tripadvisor_suggestions = fetch_tripadvisor_data('304554', interests)
    youtube_videos = fetch_youtube_videos(interests, location)
    airbnb_suggestions = fetch_airbnb_suggestions(interests, location)

    return {
        'tripadvisor': tripadvisor_suggestions,
        'youtube': youtube_videos,
        'airbnb': airbnb_suggestions
    }


def save_user(email, name, password, likes, frequency):
    if not os.path.exists(USERS_FILE):
        with open(USERS_FILE, 'w') as f:
            json.dump({}, f)

    with open(USERS_FILE, 'r') as f:
        users = json.load(f)

    users[email] = {
        'name': name,
        'email': email,
        'password': password,
        'likes': likes,
        'frequency': frequency,
        'created_at': datetime.now().isoformat()
    }

    with open(USERS_FILE, 'w') as f:
        json.dump(users, f, indent=4)


if __name__ == '__main__':
    app.run(debug=True)
