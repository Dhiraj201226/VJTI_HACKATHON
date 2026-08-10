import re

def main():
    file_path = 'backend/services/llm_service.py'
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    helper_code = '''
def _call_ollama(messages, target_model, options=None):
    import requests
    payload = {
        "model": target_model,
        "messages": messages,
        "stream": False
    }
    if options:
        payload["options"] = options
    try:
        res = requests.post("http://localhost:11434/api/chat", json=payload, timeout=3000)
        res.raise_for_status()
        return res.json()["message"]["content"]
    except requests.exceptions.HTTPError as e:
        error_msg = str(e)
        try:
            error_msg = res.json().get("error", str(e))
        except:
            pass
        raise RuntimeError(f"Ollama error: {error_msg}. (Make sure the model '{target_model}' is downloaded via 'ollama pull {target_model}')")
    except Exception as e:
        raise RuntimeError(f"Ollama connection failed: {e}")
'''
    if '_call_ollama' not in content:
        content = content.replace('from config import settings\n', 'from config import settings\n' + helper_code)

    # Replace specific blocks
    # Block 1
    pattern1 = re.compile(r'res = requests\.post\("http://localhost:11434/api/chat", json=\{\s*"model": target_model,\s*"messages": messages,\s*"stream": False,\s*"format": "json",\s*"options": \{"temperature": 0\.2, "num_ctx": 4096, "num_predict": 2000\}\s*\}, timeout=3000\)\s*res\.raise_for_status\(\)\s*content = res\.json\(\)\["message"\]\["content"\]\s*except requests\.exceptions\.HTTPError.*?except Exception.*?raise RuntimeError\(.*?e\}\)', re.DOTALL)
    content = pattern1.sub('content = _call_ollama(messages, target_model, {"temperature": 0.2, "num_ctx": 4096, "num_predict": 2000})', content)

    # Block 2
    pattern2 = re.compile(r'import requests\s*res = requests\.post\("http://localhost:11434/api/chat", json=\{\s*"model": target_model,\s*"messages": messages,\s*"stream": False\s*\}\)\s*res\.raise_for_status\(\)\s*return res\.json\(\)\["message"\]\["content"\]', re.DOTALL)
    content = pattern2.sub('return _call_ollama(messages, target_model)', content)

    # Block 3
    pattern3 = re.compile(r'import requests\s*res = requests\.post\("http://localhost:11434/api/chat", json=\{\s*"model": target_model,\s*"messages": messages,\s*"stream": False\s*\}\)\s*return res\.json\(\)\["message"\]\["content"\]', re.DOTALL)
    content = pattern3.sub('return _call_ollama(messages, target_model)', content)
    
    # Block 4
    pattern4 = re.compile(r'import requests\s*res = requests\.post\("http://localhost:11434/api/chat", json=\{\s*"model": target_model,\s*"messages": messages,\s*"stream": False\s*\}\)\s*content = res\.json\(\)\["message"\]\["content"\]', re.DOTALL)
    content = pattern4.sub('content = _call_ollama(messages, target_model)', content)

    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(content)
        
    print("Refactored successfully")

if __name__ == "__main__":
    main()
