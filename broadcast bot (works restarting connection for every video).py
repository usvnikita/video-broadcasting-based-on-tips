import subprocess
import time
import collections
import os
import requests
import json

# --- MAIN CONFIGURATION ---
CONFIG = {
    "USERNAME": "",
    "STREAM_KEY": "",
    "API_TOKEN": "",
    "RTMP_URL": "",
    "VIDEOS_PATH": "./",
    "SCREENSAVER_FILE": "screensaver_test.mp4",
    "VIDEO_MAPPING": {
        "!q1": "queue1.mp4",
        "!q2": "queue2.mp4",
        "!q3": "queue3.mp4",
        "!small": "small_test.mp4",
    },
}
# --- END OF CONFIGURATION ---

video_queue = collections.deque()
current_process = None
next_events_url = f""

# --- FUNCTIONS ---

def fetch_events():
    """Fetches new events using the official long-polling method with correct headers and parsing."""
    global next_events_url
    
    # These headers are ESSENTIAL to prevent 429 errors. Do not remove them.
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/108.0.0.0 Safari/537.36",
        "Origin": ""
    }
    
    try:
        response = requests.get(next_events_url, timeout=95, headers=headers)
        
        if response.status_code == 200:
            data = response.json()
            next_events_url = data.get('nextUrl', next_events_url)
            return data.get('events', [])
        else:
            print(f"API Error: Status Code {response.status_code}. Waiting 30 seconds before retry.")
            time.sleep(30)

    except requests.exceptions.RequestException as e:
        print(f"A network error occurred: {e}. Waiting 30 seconds before retry.")
        time.sleep(30)
    
    return []


def start_stream(video_path, loop=False):
    """Starts ffmpeg with direct stream copy (-c copy)."""
    global current_process
    full_path = os.path.join(CONFIG['VIDEOS_PATH'], video_path)
    if not os.path.exists(full_path):
        print(f"ERROR: Video file not found: {full_path}")
        return

    print(f"Starting stream for video: {full_path} (Mode: Stream Copy)")
    command = ['ffmpeg', '-re']
    if loop:
        command.extend(['-stream_loop', '-1'])
    
    command.extend([
        '-i', full_path,
        '-c', 'copy',
        '-f', 'flv',
        f"{CONFIG['RTMP_URL']}{CONFIG['STREAM_KEY']}"
    ])
    current_process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def stop_stream():
    """Stops the current ffmpeg process."""
    global current_process
    if current_process:
        print("Stopping current stream...")
        current_process.terminate()
        try:
            current_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            current_process.kill()
        current_process = None
        print("Stream stopped.")

# --- MAIN BOT LOOP ---

print("Bot starting up...")
stop_stream()
start_stream(CONFIG['SCREENSAVER_FILE'], loop=True)

while True:
    events = fetch_events()
    if events:
        is_queue_empty_before_add = not video_queue
        for event in events:
            if event.get('method') == 'chatMessage':
                event_object = event.get('object', {}) 
                user = event_object.get('user', 'anon')
                
                message_dict = event_object.get('message', {})
                message_text = message_dict.get('message', '').strip()
                
                if message_text in CONFIG['VIDEO_MAPPING']:
                    video_file = CONFIG['VIDEO_MAPPING'][message_text]
                    print(f"Received command '{message_text}' from {user}. Adding {video_file} to queue.")
                    video_queue.append((user, video_file))
        
        if is_queue_empty_before_add and video_queue:
            stop_stream()

    if not current_process or current_process.poll() is not None:
        if current_process:
             print("Video has finished.")
             current_process = None
             if video_queue:
                 video_queue.popleft()

        if video_queue:
            user, video_to_play = video_queue[0]
            start_stream(video_to_play)
        else:
            if not current_process:
                start_stream(CONFIG['SCREENSAVER_FILE'], loop=True)
    time.sleep(0.1)
