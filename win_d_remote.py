from flask import Flask, request, render_template_string, jsonify
import pyautogui
import pygetwindow as gw
import socket
import threading
import time

app = Flask(__name__)

# --- Configuration ---
PORT = 5000

# List of window titles to ignore (system tools, background overlays, etc.)
EXCLUSION_LIST = [
    "", 
    "Program Manager", 
    "NVIDIA GeForce Overlay",
    "Windows Input Experience",
    "Cortana",
    "Settings", # Typically hides OS settings
    "Default IME", # Input Method Editor
]
# ---------------------

# --- HTML Template (Same as before, renders the dynamic list) ---
HTML_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Remote Window Switcher</title>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        body { font-family: Arial, sans-serif; display: flex; flex-direction: column; align-items: center; justify-content: flex-start; min-height: 100vh; margin: 0; padding-top: 20px; background-color: #f5f8fb; }
        .container { text-align: center; padding: 25px; background: white; border-radius: 10px; box-shadow: 0 4px 12px rgba(0,0,0,0.1); width: 90%; max-width: 600px; }
        h1 { color: #34495e; margin-bottom: 5px; }
        p { color: #7f8c8d; font-size: 0.9em; margin-bottom: 20px; }
        .controls { margin-top: 20px; }
        .window-list { 
            list-style: none; padding: 0; max-height: 400px; overflow-y: auto; 
            border: 1px solid #ddd; border-radius: 5px; background: #fafafa;
        }
        .window-item {
            padding: 12px; margin-bottom: 5px; background: #fff;
            border-bottom: 1px solid #eee; display: flex; justify-content: space-between;
            align-items: center;
        }
        .window-item:last-child { border-bottom: none; }
        .focus-btn {
            background-color: #3498db;
            color: white;
            border: none;
            padding: 8px 15px;
            border-radius: 5px;
            cursor: pointer;
            transition: background-color 0.2s;
        }
        .focus-btn:hover { background-color: #2980b9; }
        #status { margin-top: 15px; color: #2ecc71; font-weight: bold; }
        .refresh-btn {
            background-color: #f39c12;
            color: white;
            border: none;
            padding: 10px 20px;
            border-radius: 5px;
            cursor: pointer;
            margin-bottom: 15px;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>Remote Window Switcher</h1>
        <p>Click 'Refresh' to update the list of active applications. Click 'Focus' to bring one forward.</p>
        
        <button class="refresh-btn" onclick="location.reload()">Refresh Window List</button>

        <ul class="window-list">
            {% for window_title, window_id in windows %}
            <li class="window-item">
                <span>{{ loop.index }}. {{ window_title }}</span>
                <button class="focus-btn" onclick="focusWindow('{{ window_id }}')">Open/Focus</button>
            </li>
            {% endfor %}
            {% if not windows %}
            <li class="window-item" style="justify-content: center; color: #e74c3c;">No user-opened applications found.</li>
            {% endif %}
        </ul>

        <div class="controls">
            <button class="focus-btn" style="background-color: #e74c3c;" onclick="triggerWinD()">
                Minimize All (Win+D)
            </button>
        </div>
        
        <div id="status"></div>
    </div>

    <script>
        function sendAction(endpoint, payload = {}) {
            document.getElementById('status').innerText = 'Sending request...';
            
            fetch(endpoint, { 
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(payload)
            })
            .then(response => response.json())
            .then(data => {
                 document.getElementById('status').innerText = data.message;
            })
            .catch(error => {
                document.getElementById('status').innerText = 'Request failed.';
            });
        }
        
        function focusWindow(window_id) {
            sendAction('/focus', { id: window_id });
        }

        function triggerWinD() {
            sendAction('/wind');
        }
    </script>
</body>
</html>
"""

# --- Utility to get local IP ---
def get_local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.254.148.1', 1)) 
        IP = s.getsockname()[0]
    except Exception:
        IP = '127.0.0.1'
    finally:
        s.close()
    return IP

def execute_action_in_thread(target_func, *args):
    """Executes a function in a new thread."""
    threading.Thread(target=target_func, args=args).start()

# --- Window Management Functions ---

def get_active_windows():
    """Lists user-opened windows, excluding system processes."""
    
    all_windows = gw.getAllWindows()
    active_windows = []
    
    for win in all_windows:
        title = win.title.strip()
        
        # 1. Check if the window is currently minimized (and skip if it is)
        # Note: If you want to list minimized windows too, remove the `if win.isMinimized:` check.
        if win.isMinimized:
            continue
            
        # 2. Filter out windows based on the title exclusion list
        if title and title not in EXCLUSION_LIST:
            # We use the raw _hWnd attribute as a unique identifier for the OS (Windows)
            # We also check for duplication (many apps create multiple internal windows)
            if not any(item[0] == title for item in active_windows):
                window_id = str(win._hWnd) if hasattr(win, '_hWnd') else title 
                active_windows.append((title, window_id))
            
    # Sort the list alphabetically by title
    active_windows.sort(key=lambda x: x[0])
    
    return active_windows

def focus_specific_window(target_id):
    """Activates, restores, and maximizes a window based on its ID."""
    try:
        window = None
        
        # 1. Search by HWND handle (most reliable on Windows)
        all_windows = gw.getAllWindows()
        for win in all_windows:
            if hasattr(win, '_hWnd') and str(win._hWnd) == target_id:
                 window = win
                 break
        
        # 2. If found, activate, restore (un-minimize), and maximize
        if window:
            # Ensure the window is visible and not minimized
            if window.isMinimized:
                window.restore() 
                time.sleep(0.1) # Give OS a moment
            
            # Bring to front
            window.activate()
            time.sleep(0.1)
            
            # Maximizing ensures it covers the desktop properly
            if not window.isMaximized:
                window.maximize()

            print(f"Successfully focused, restored, and maximized: {window.title}")
            return True
        else:
            print(f"Window with ID {target_id} not found.")
            return False
            
    except Exception as e:
        print(f"Error focusing window: {e}")
        return False

def execute_win_d():
    """Simulates Windows Key + D."""
    try:
        pyautogui.hotkey('win', 'd')
        print("Win+D executed.")
    except Exception as e:
        print(f"Error executing Win+D: {e}")


# --- Flask Routes ---

@app.route('/')
def index():
    active_windows = get_active_windows()
    return render_template_string(HTML_TEMPLATE, windows=active_windows)

@app.route('/wind', methods=['POST'])
def handle_win_d():
    execute_action_in_thread(execute_win_d)
    return jsonify({'status': 'success', 'message': "Win+D (Minimize All) executed."}), 200

@app.route('/focus', methods=['POST'])
def handle_focus():
    data = request.get_json()
    window_id = data.get('id')
    
    if not window_id:
        return jsonify({'status': 'error', 'message': 'Missing window ID.'}), 400

    execute_action_in_thread(focus_specific_window, window_id)
    
    return jsonify({'status': 'success', 'message': f"Attempting to open and focus window..."}), 200

if __name__ == '__main__':
    local_ip = get_local_ip()
    
    print("----------------------------------------------------------------")
    print("REMOTE WINDOW SWITCHER STARTED (FILTERED)")
    print(f"Access this server from your phone at: http://{local_ip}:{PORT}")
    print("\nNote: System windows like Program Manager are filtered out.")
    print("----------------------------------------------------------------")
    
    app.run(host='0.0.0.0', port=PORT, debug=False)