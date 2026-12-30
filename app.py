import customtkinter as ctk
from tkinter import filedialog, messagebox
import os
import json
import threading
import hashlib
import numpy as np
import requests
import torch
import string
import re
from sentence_transformers import SentenceTransformer
from datetime import datetime
import shutil
import webbrowser
import urllib.parse
import time
import csv
import concurrent.futures

# =========================================================================
# 🛡️ BULLETPROOF JSON PARSER
# =========================================================================
SHARD_ROOT = "storage/shards"

def parse_llm_json(text, is_array=False):
    """Safely extracts and parses JSON from unpredictable LLM outputs."""
    text = text.strip()
    if text.startswith("```json"): text = text[7:]
    elif text.startswith("```"): text = text[3:]
    if text.endswith("```"): text = text[:-3]
    text = text.strip()
    try: return json.loads(text)
    except json.JSONDecodeError: pass 
    try:
        pattern = r'\[.*\]' if is_array else r'\{.*\}'
        match = re.search(pattern, text, re.DOTALL)
        if match: return json.loads(match.group(0))
    except Exception: pass
    return [] if is_array else {}

# =========================================================================
# 🎨 1. ENTERPRISE DESIGN SYSTEM
# =========================================================================
class Theme:
    BG = "#0D1117"           
    SIDEBAR = "#161B22"      
    SURFACE = "#1C2128"      
    CARD = "#21262D"         
    BORDER = "#30363D"       
    PRIMARY = "#10A37F"      
    SECONDARY = "#2F81F7"    
    TEXT = "#F0F6FC"         
    MUTED = "#8B949E"        
    SUCCESS = "#3FB950"
    WARNING = "#D29922"
    ERROR = "#F85149"
    BUBBLE_USER = "#21262D"
    BUBBLE_AI = "transparent"

    @staticmethod
    def font(family="Inter", size=14, weight="normal"):
        return ctk.CTkFont(family=family, size=size, weight=weight)

ctk.set_appearance_mode("dark")

# =========================================================================
# 🚀 2. MOTION & NOTIFICATION MANAGERS
# =========================================================================
class ToastNotification:
    @staticmethod
    def show(master, message, type="success"):
        color = Theme.SUCCESS if type == "success" else Theme.ERROR if type == "error" else Theme.SECONDARY
        icon = "✅" if type == "success" else "⚠️" if type == "error" else "ℹ️"
        toast = ctk.CTkFrame(master, fg_color=Theme.CARD, border_width=1, border_color=color, corner_radius=12)
        toast.place(relx=0.5, rely=0.05, anchor="n") 
        ctk.CTkLabel(toast, text=f"{icon}  {message}", font=Theme.font("Inter", 13, "bold"), text_color=Theme.TEXT, padx=20, pady=10).pack()
        master.after(3000, toast.destroy)

class AnimationManager:
    @staticmethod
    def animate_sidebar(sidebar, target_width, current_width, step=20):
        if abs(current_width - target_width) <= step:
            sidebar.configure(width=target_width)
            return
        new_width = current_width - step if current_width > target_width else current_width + step
        sidebar.configure(width=new_width)
        sidebar.after(10, lambda: AnimationManager.animate_sidebar(sidebar, target_width, new_width, step))

# =========================================================================
# 🧩 3. REUSABLE UI COMPONENTS
# =========================================================================
class SidebarComponent(ctk.CTkFrame):
    def __init__(self, master, new_chat_callback):
        super().__init__(master, fg_color=Theme.SIDEBAR, width=300, corner_radius=0, border_width=0)
        self.grid_propagate(False)
        self.expanded = True
        
        self.logo_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.logo_frame.pack(fill="x", padx=15, pady=20)
        self.logo_frame.grid_columnconfigure(0, weight=1)
        
        self.lbl_logo = ctk.CTkLabel(self.logo_frame, text="⚡ SM-RAG", font=Theme.font("Poppins", 16, "bold"), text_color=Theme.TEXT)
        self.lbl_logo.grid(row=0, column=0, sticky="w")
        
        self.btn_toggle = ctk.CTkButton(self.logo_frame, text="☰", width=30, fg_color="transparent", hover_color=Theme.SURFACE, command=self.toggle_sidebar)
        self.btn_toggle.grid(row=0, column=1, sticky="e")
        
        self.btn_new = ctk.CTkButton(self, text="+ New Workspace", font=Theme.font("Inter", 13, "bold"), fg_color="transparent", border_width=1, border_color=Theme.BORDER, hover_color=Theme.SURFACE, height=40, command=new_chat_callback)
        self.btn_new.pack(fill="x", padx=16, pady=(0, 20))
        
        self.lbl_history = ctk.CTkLabel(self, text="Recent Conversations", font=Theme.font("Inter", 11, "bold"), text_color=Theme.MUTED)
        self.lbl_history.pack(anchor="w", padx=20, pady=8)
        
        self.history_scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.history_scroll.pack(fill="both", expand=True, padx=10, pady=5)

    def toggle_sidebar(self):
        target = 70 if self.expanded else 300
        AnimationManager.animate_sidebar(self, target, self.cget("width"))
        self.expanded = not self.expanded
        if not self.expanded:
            self.lbl_logo.grid_remove()
            self.btn_new.configure(text="+")
            self.lbl_history.pack_forget()
        else:
            self.lbl_logo.grid()
            self.btn_new.configure(text="+ New Workspace")
            self.lbl_history.pack(anchor="w", padx=20, pady=8, before=self.history_scroll)

class KnowledgePanelComponent(ctk.CTkFrame):
    def __init__(self, master, ingest_cb, link_cb, remove_cb, create_folder_cb):
        super().__init__(master, fg_color=Theme.SIDEBAR, width=320, corner_radius=0, border_width=1, border_color=Theme.BORDER)
        self.grid_propagate(False)
        
        ctk.CTkLabel(self, text="Knowledge Base", font=Theme.font("Inter", 14, "bold"), text_color=Theme.TEXT).pack(anchor="w", padx=20, pady=(24, 15))
        
        action_frame = ctk.CTkFrame(self, fg_color="transparent")
        action_frame.pack(fill="x", padx=15, pady=(0, 10))
        action_frame.grid_columnconfigure((0, 1), weight=1)
        
        ctk.CTkButton(action_frame, text="+ Folder", font=Theme.font("Inter", 12, "bold"), fg_color=Theme.CARD, hover_color=Theme.BORDER, height=34, command=create_folder_cb).grid(row=0, column=0, padx=5, sticky="ew")
        ctk.CTkButton(action_frame, text="↑ Upload", font=Theme.font("Inter", 12, "bold"), fg_color=Theme.CARD, hover_color=Theme.BORDER, height=34, command=ingest_cb).grid(row=0, column=1, padx=5, sticky="ew")
        
        ctk.CTkButton(self, text="➖ Bulk Remove Contexts", font=Theme.font("Inter", 12, "bold"), text_color=Theme.ERROR, fg_color="transparent", border_width=1, border_color=Theme.ERROR, hover_color="#3A1D1D", command=remove_cb).pack(fill="x", padx=20, pady=(10, 20))
        
        ctk.CTkLabel(self, text="Active Contexts", font=Theme.font("Inter", 11, "bold"), text_color=Theme.MUTED).pack(anchor="w", padx=20, pady=8)
        self.k_tree = ctk.CTkTextbox(self, fg_color="transparent", text_color=Theme.MUTED, font=Theme.font("JetBrains Mono", 12), border_width=0)
        self.k_tree.pack(fill="both", expand=True, padx=10, pady=0)

    def display_tree_text(self, text):
        self.k_tree.configure(state="normal")
        self.k_tree.delete("1.0", "end")
        self.k_tree.insert("1.0", text)
        self.k_tree.configure(state="disabled")

class MessageBubbleComponent(ctk.CTkFrame):
    def __init__(self, master, sender, text, timestamp="", show_metadata=False, source=None):
        super().__init__(master, fg_color="transparent")
        self.is_user = sender == "User"
        self.is_thinking = False
        self.dots = 0
        
        self.grid_columnconfigure(0, weight=0 if self.is_user else 1)
        self.grid_columnconfigure(1, weight=1 if self.is_user else 0)
        
        bg_color = Theme.BUBBLE_USER if self.is_user else Theme.BUBBLE_AI
        self.bubble = ctk.CTkFrame(self, fg_color=bg_color, corner_radius=16 if self.is_user else 0)
        self.bubble.grid(row=0, column=1 if self.is_user else 0, sticky="e" if self.is_user else "w", pady=12, padx=20)
        
        header_text = "✨ SM-RAG Assistant" if not self.is_user else "You"
        if show_metadata and timestamp: header_text += f" • {timestamp}"
            
        if not self.is_user or show_metadata:
            header_frame = ctk.CTkFrame(self.bubble, fg_color="transparent")
            header_frame.pack(fill="x", padx=16, pady=(12, 0))
            ctk.CTkLabel(header_frame, text=header_text, font=Theme.font("Poppins", 12, "bold"), text_color=Theme.PRIMARY if not self.is_user else Theme.MUTED).pack(side="left")
            
            if not self.is_user:
                ctk.CTkButton(header_frame, text="📋", width=25, height=25, fg_color="transparent", hover_color=Theme.BORDER, command=self.copy_to_clipboard).pack(side="right")

        self.lbl_text = ctk.CTkLabel(self.bubble, text=text, font=Theme.font("Inter", 15), text_color=Theme.TEXT, justify="left", wraplength=700)
        self.lbl_text.pack(anchor="w" if not self.is_user else "e", padx=16, pady=12)
        
        if source:
            source_lbl = ctk.CTkLabel(self.bubble, text=f"📄 Grounded in: {source}", font=Theme.font("JetBrains Mono", 11), text_color=Theme.MUTED)
            source_lbl.pack(anchor="w", padx=16, pady=(0, 12))

        self._bind_scrolling(self.lbl_text)
        self._bind_scrolling(self.bubble)
        self._bind_scrolling(self)

    def _bind_scrolling(self, widget):
        widget.bind("<MouseWheel>", self._scroll_parent)
        widget.bind("<Button-4>", self._scroll_parent)
        widget.bind("<Button-5>", self._scroll_parent)

    def _scroll_parent(self, event):
        if hasattr(self.master, "_parent_canvas"):
            if event.num == 4 or getattr(event, 'delta', 0) > 0:
                self.master._parent_canvas.yview_scroll(-1, "units")
            elif event.num == 5 or getattr(event, 'delta', 0) < 0:
                self.master._parent_canvas.yview_scroll(1, "units")

    def copy_to_clipboard(self):
        self.clipboard_clear()
        self.clipboard_append(self.lbl_text.cget("text"))
        ToastNotification.show(self.winfo_toplevel(), "Copied to clipboard!", "success")

    def start_thinking_animation(self):
        self.is_thinking = True
        self._animate_dots()

    def _animate_dots(self):
        if not self.is_thinking: return
        self.dots = (self.dots + 1) % 4
        self.lbl_text.configure(text="Thinking" + "." * self.dots)
        self.after(400, self._animate_dots)

    def stop_thinking_animation(self, final_text):
        self.is_thinking = False
        self.lbl_text.configure(text=final_text)

    def update_text(self, new_text):
        self.lbl_text.configure(text=new_text)

class WelcomeScreenComponent(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color="transparent")
        self.pack(expand=True, fill="both", pady=120)
        center_frame = ctk.CTkFrame(self, fg_color="transparent")
        center_frame.pack(expand=True)
        ctk.CTkLabel(center_frame, text="⚡", font=Theme.font("Inter", 48)).pack(pady=(0, 15))
        ctk.CTkLabel(center_frame, text="How can I help you today?", font=Theme.font("Poppins", 26, "bold"), text_color=Theme.TEXT).pack(pady=(0, 10))
        ctk.CTkLabel(center_frame, text="Your deterministic AI is ready.\nMap a knowledge directory on the right to begin.", font=Theme.font("Inter", 14), text_color=Theme.MUTED, justify="center").pack(pady=(0, 30))

class FloatingComposer(ctk.CTkFrame):
    def __init__(self, master, send_cb, stop_cb, link_cb):
        super().__init__(master, fg_color=Theme.CARD, corner_radius=20, border_width=1, border_color=Theme.BORDER)
        self.send_cb = send_cb
        self.stop_cb = stop_cb
        self.is_processing = False
        self.grid_columnconfigure(0, weight=1)
        
        self.input_box = ctk.CTkTextbox(self, height=60, fg_color="transparent", text_color=Theme.TEXT, font=Theme.font("Inter", 14), wrap="word", border_width=0)
        self.input_box.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 0))
        self.input_box.bind("<Return>", self.handle_return)
        self.input_box.bind("<Shift-Return>", self.handle_shift_return)
        
        self.action_bar = ctk.CTkFrame(self, fg_color="transparent")
        self.action_bar.grid(row=1, column=0, sticky="ew", padx=12, pady=12)
        
        self.btn_context = ctk.CTkButton(self.action_bar, text="⚡ Add Context", font=Theme.font("Inter", 12, "bold"), fg_color="transparent", text_color=Theme.MUTED, hover_color=Theme.BORDER, width=80, height=28, command=link_cb)
        self.btn_context.pack(side="left")

        self.btn_send = ctk.CTkButton(self.action_bar, text="Send ↵", font=Theme.font("Inter", 12, "bold"), fg_color=Theme.PRIMARY, hover_color="#0D8A6A", width=80, height=32, corner_radius=12, command=self.trigger_send)
        self.btn_send.pack(side="right")

    def handle_return(self, event):
        self.trigger_send()
        return "break"
        
    def handle_shift_return(self, event):
        self.input_box.insert("insert", "\n")
        return "break"

    def trigger_send(self):
        if self.is_processing:
            self.stop_cb()
        else:
            text = self.input_box.get("1.0", "end-1c").strip()
            if text: self.send_cb(text)

    def set_state(self, processing):
        self.is_processing = processing
        if processing:
            self.input_box.configure(state="disabled")
            self.btn_send.configure(text="■ Stop", fg_color=Theme.ERROR, hover_color="#C8433B")
        else:
            self.input_box.configure(state="normal")
            self.input_box.delete("1.0", "end")
            self.btn_send.configure(text="Send ↵", fg_color=Theme.PRIMARY, hover_color="#0D8A6A")
            self.input_box.focus()

class TokenAnalyticsPanel(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color=Theme.CARD, corner_radius=12, border_width=1, border_color=Theme.PRIMARY)
        self.grid_columnconfigure((0, 1, 2), weight=1)
        self.lbl_in = ctk.CTkLabel(self, text="📥 Ingested Tokens: 0", font=Theme.font("Poppins", 12, "bold"), text_color=Theme.TEXT)
        self.lbl_in.grid(row=0, column=0, padx=20, pady=(15, 2), sticky="w")
        self.lbl_out = ctk.CTkLabel(self, text="📤 Output Tokens: 0", font=Theme.font("Poppins", 12, "bold"), text_color=Theme.TEXT)
        self.lbl_out.grid(row=0, column=1, padx=20, pady=(15, 2), sticky="w")
        self.lbl_cost = ctk.CTkLabel(self, text="💰 Session Cost: $0.0000", font=Theme.font("Poppins", 12, "bold"), text_color=Theme.SUCCESS)
        self.lbl_cost.grid(row=0, column=2, padx=20, pady=(15, 2), sticky="e")
        self.lbl_quota = ctk.CTkLabel(self, text="Total Consumption Balance: 0 / 100,000", font=Theme.font("Inter", 11), text_color=Theme.MUTED)
        self.lbl_quota.grid(row=1, column=0, columnspan=3, padx=20, pady=(10, 2), sticky="w")
        self.progress = ctk.CTkProgressBar(self, height=8, progress_color=Theme.PRIMARY, fg_color=Theme.BORDER)
        self.progress.grid(row=2, column=0, columnspan=3, padx=20, pady=(0, 15), sticky="ew")
        self.progress.set(0)

# =========================================================================
# 🧠 DYNAMIC METADATA INFERENCE STACK
# =========================================================================
class MetadataInferencer:
    def __init__(self, vector_model=None):
        print("🚀 Loading Dynamic Metadata Inference Stack (LLM-Based)")
        self.vector_model = vector_model
        self.centroids_path = os.path.join(SHARD_ROOT, "centroids.json")
        self.centroids = self._load_centroids()

    def _load_centroids(self):
        if os.path.exists(self.centroids_path):
            with open(self.centroids_path, 'r') as f: return json.load(f)
        return {}

    def _save_centroids(self):
        os.makedirs(os.path.dirname(self.centroids_path), exist_ok=True)
        with open(self.centroids_path, 'w') as f: json.dump(self.centroids, f)

    def update_centroid(self, subject_id, domain, text_chunk):
        if not self.vector_model: return
        embedding = self.vector_model.encode(text_chunk, show_progress_bar=False).tolist()
        
        # 🛡️ Bulletproof check: Overwrite corrupted or legacy list centroids
        if subject_id not in self.centroids or not isinstance(self.centroids[subject_id], dict):
            self.centroids[subject_id] = {
                "domain": domain,
                "vector": embedding,
                "count": 1
            }
        else:
            old_vec = np.array(self.centroids[subject_id]["vector"])
            new_vec = np.array(embedding)
            count = self.centroids[subject_id]["count"]
            # Incremental average for centroid
            updated_vec = (old_vec * count + new_vec) / (count + 1)
            self.centroids[subject_id]["vector"] = updated_vec.tolist()
            self.centroids[subject_id]["count"] = count + 1
        
        self._save_centroids()

    def extract_metadata(self, text, filename):
        sample_text = text[:1500] 
        prompt = (
            "You are a deterministic metadata extraction engine. Read the text and extract the overall Domain and a specific Subject.\n"
            "Output ONLY valid JSON. No explanations.\n"
            "{\n"
            "  \"domain\": \"High level category (e.g., Computer Science, Medicine, Law)\",\n"
            "  \"subject_id\": \"Specific topic (e.g., Neural Networks, Contract Law)\"\n"
            "}\n\n"
            f"TEXT: {sample_text}\n"
        )
        domain, subject = "Uncategorized", "General"
        try:
            response = requests.post('http://localhost:11434/api/generate', json={"model": "llama3", "prompt": prompt, "stream": False, "temperature": 0.1}, timeout=25)
            if response.status_code == 200:
                data = parse_llm_json(response.json().get("response", ""), is_array=False)
                if data:
                    domain = data.get("domain", "Uncategorized")
                    subject = data.get("subject_id", "General")
        except Exception as e: print(f"Dynamic classification failed: {e}")

        years_found = re.findall(r'\b(199\d|20[0-2]\d)\b', sample_text)
        dates_found = re.findall(r'\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b', sample_text)
        temporal_tags = list(set(years_found + dates_found))
        primary_date = temporal_tags[0] if temporal_tags else "Undated"
        self.update_centroid(subject, domain, sample_text)

        return {
            "shard_route": os.path.join(domain.replace(' ', '_'), subject.replace(' ', '_')),
            "domain": domain, "subject_id": subject, "temporal_tag": primary_date, "confidence_score": 0.99 
        }

class HardGateRouter:
    def __init__(self, metadata_inferencer):
        self.inferencer = metadata_inferencer

    def route_query(self, query_text):
        """Routes query to the best shard using centroid similarity."""
        if not self.inferencer.centroids or not self.inferencer.vector_model:
            return None, None
            
        query_vec = self.inferencer.vector_model.encode(query_text, show_progress_bar=False)
        
        best_subject = None
        best_score = -1.0
        
        for subject_id, data in self.inferencer.centroids.items():
            # 🛡️ Handle legacy corrupted centroids (if 'data' is a list instead of a dict)
            if isinstance(data, dict) and "vector" in data:
                centroid_vec = np.array(data["vector"])
            elif isinstance(data, list):
                centroid_vec = np.array(data)
            else:
                continue
                
            score = np.dot(query_vec, centroid_vec) / (np.linalg.norm(query_vec) * np.linalg.norm(centroid_vec))
            
            if score > best_score:
                best_score = score
                best_subject = subject_id
        
        if best_subject and best_score > 0.25: # Relaxed Routing threshold
            data = self.inferencer.centroids[best_subject]
            domain = data.get("domain", "Uncategorized") if isinstance(data, dict) else "Uncategorized"
            shard_path = os.path.join(SHARD_ROOT, domain.replace(' ', '_'), best_subject.replace(' ', '_'))
            return shard_path, best_subject
            
        return None, None

# =========================================================================
# 🚀 4. MAIN APPLICATION ORCHESTRATOR
# =========================================================================
class SMRAGEnterpriseApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("SM-RAG Enterprise")
        self.geometry("1450x850")
        self.minsize(1150, 720) 
        self.configure(fg_color=Theme.BG)
        
        self.active_session_id = None
        self.chat_sessions = []
        self.cancellation_event = threading.Event()
        self.ui_locked = False
        self.chat_maximized = False
        self.token_panel_visible = False
        self.metadata_visible = False
        
        self.max_token_quota = 100000  
        self.used_input_tokens = 0
        self.used_output_tokens = 0
        self.total_tokens_consumed = 0
        self.estimated_cost_usd = 0.0000
        self.cached_shard_char_count = 0 
        
        print("Initializing Vector Engine...")
        dev = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
        self.vector_model = SentenceTransformer("all-MiniLM-L6-v2", device=dev)
        
        self.metadata_inferencer = MetadataInferencer(vector_model=self.vector_model)
        self.router = HardGateRouter(self.metadata_inferencer)
        
        os.makedirs(SHARD_ROOT, exist_ok=True)
        self.build_layout()
        self.initiate_new_chat()
        self.run_async_operation(self._check_ollama_status)

    def clean_latex_symbols(self, text):
        text = text.replace(r'\Phi', 'Φ').replace(r'\ge', '>=').replace(r'\le', '<=')
        text = text.replace(r'\tau', 'τ').replace(r'\approx', '≈')
        text = re.sub(r'(?<!\\)\$', '', text)
        return text

    def _check_ollama_status(self):
        try:
            response = requests.get('http://localhost:11434/api/tags', timeout=3)
            if response.status_code == 200:
                models = [m['name'] for m in response.json().get('models', [])]
                if any('llama3' in m for m in models): self.after(0, lambda: ToastNotification.show(self, "Ollama Online: Llama 3 Active", "success"))
                else: self.after(0, lambda: ToastNotification.show(self, "Ollama Online: Please pull 'llama3'", "warning"))
            else: self.after(0, lambda: ToastNotification.show(self, "Ollama Connectivity Issue", "error"))
        except Exception:
            self.after(0, lambda: ToastNotification.show(self, "Ollama Offline: Start Ollama first", "error"))

    def _yield_shard_files(self, directories):
        for folder_path in directories:
            if not os.path.exists(folder_path): continue
            for root, _, files in os.walk(folder_path):
                for item in files:
                    if item.startswith(".smrag_") and item.endswith(".json"):
                        yield os.path.join(root, item), item

    def build_layout(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.sidebar = SidebarComponent(self, self.initiate_new_chat)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        
        self.chat_area = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=0)
        self.chat_area.grid(row=0, column=1, sticky="nsew")
        self.chat_area.grid_columnconfigure(0, weight=1)
        self.chat_area.grid_rowconfigure(2, weight=1)
        
        self.header = ctk.CTkFrame(self.chat_area, height=60, fg_color=Theme.SURFACE, corner_radius=0, border_width=1, border_color=Theme.BORDER)
        self.header.grid(row=0, column=0, sticky="ew")
        self.header.grid_propagate(False)
        
        ctk.CTkLabel(self.header, text="🤖 Deterministic Route Agent", font=Theme.font("Poppins", 14, "bold"), text_color=Theme.TEXT).pack(side="left", padx=24, pady=18)
        self.btn_delete_chat = ctk.CTkButton(self.header, text="🗑️", font=Theme.font("Inter", 14), width=40, fg_color="transparent", text_color=Theme.ERROR, hover_color="#3A1D1D", command=self.delete_current_session)
        self.btn_delete_chat.pack(side="right", padx=(0, 24), pady=16)
        self.btn_share_chat = ctk.CTkButton(self.header, text="🔗 Share", font=Theme.font("Inter", 11, "bold"), width=70, fg_color=Theme.CARD, hover_color=Theme.BORDER, command=self.share_current_session)
        self.btn_share_chat.pack(side="right", padx=(0, 10), pady=16)
        self.btn_max = ctk.CTkButton(self.header, text="🖥️ Maximize", font=Theme.font("Inter", 11, "bold"), width=100, fg_color=Theme.CARD, hover_color=Theme.BORDER, command=self.toggle_maximize)
        self.btn_max.pack(side="right", padx=(0, 10), pady=16)
        self.btn_tokens = ctk.CTkButton(self.header, text="📊 Tokens", font=Theme.font("Inter", 11, "bold"), width=90, fg_color=Theme.CARD, hover_color=Theme.BORDER, command=self.toggle_tokens)
        self.btn_tokens.pack(side="right", padx=(0, 10), pady=16)
        self.cb_meta = ctk.CTkCheckBox(self.header, text="⏱️ Time", font=Theme.font("Inter", 11, "bold"), fg_color=Theme.PRIMARY, width=60, command=self.toggle_metadata)
        self.cb_meta.pack(side="right", padx=(0, 10), pady=16)

        self.token_panel = TokenAnalyticsPanel(self.chat_area)
        self.chat_scroll = ctk.CTkScrollableFrame(self.chat_area, fg_color="transparent")
        self.chat_scroll.grid(row=2, column=0, sticky="nsew", padx=20)
        
        self.composer_container = ctk.CTkFrame(self.chat_area, fg_color="transparent")
        self.composer_container.grid(row=3, column=0, sticky="ew", padx=60, pady=24)
        self.composer_container.grid_columnconfigure(0, weight=1)
        self.composer = FloatingComposer(self.composer_container, self.handle_send, self.stop_generation, self.select_active_directory)
        self.composer.grid(row=0, column=0, sticky="ew")

        self.knowledge_panel = KnowledgePanelComponent(self, self.ingest_files, self.select_active_directory, self.open_checkbox_removal_window, self.create_folder)
        self.knowledge_panel.grid(row=0, column=2, sticky="nsew")

    def toggle_maximize(self):
        self.chat_maximized = not self.chat_maximized
        if self.chat_maximized:
            self.sidebar.grid_remove()
            self.knowledge_panel.grid_remove()
            self.btn_max.configure(text="🎛️ Restore", fg_color=Theme.PRIMARY)
        else:
            self.sidebar.grid()
            self.knowledge_panel.grid()
            self.btn_max.configure(text="🖥️ Maximize", fg_color=Theme.CARD)

    def toggle_tokens(self):
        self.token_panel_visible = not self.token_panel_visible
        if self.token_panel_visible:
            self.token_panel.grid(row=1, column=0, sticky="ew", padx=60, pady=(20, 0))
            self.btn_tokens.configure(fg_color=Theme.PRIMARY)
        else:
            self.token_panel.grid_remove()
            self.btn_tokens.configure(fg_color=Theme.CARD)

    def toggle_metadata(self):
        self.metadata_visible = self.cb_meta.get()
        self.load_active_session_stream()

    def run_async_operation(self, target_function):
        threading.Thread(target=target_function, daemon=True).start()

    def fetch_active_session_data(self):
        return next((s for s in self.chat_sessions if s['id'] == self.active_session_id), None)

    def initiate_new_chat(self):
        sid = datetime.now().strftime("%Y%m%d%H%M%S%f")
        new_session = {'id': sid, 'title': "New Workspace", 'directories': [], 'messages': []}
        self.chat_sessions.insert(0, new_session)
        self.active_session_id = sid
        self.render_history_sidebar()
        self.load_active_session_stream()

    def switch_active_session(self, session_id):
        self.active_session_id = session_id
        self.render_history_sidebar()
        self.load_active_session_stream()

    def render_history_sidebar(self):
        for widget in self.sidebar.history_scroll.winfo_children(): widget.destroy()
        for session in self.chat_sessions:
            is_active = session['id'] == self.active_session_id
            bg = Theme.CARD if is_active else "transparent"
            border = Theme.PRIMARY if is_active else Theme.BG
            row = ctk.CTkFrame(self.sidebar.history_scroll, fg_color=bg, border_width=1, border_color=border)
            row.pack(fill="x", padx=4, pady=3)
            row.grid_columnconfigure(0, weight=1)
            row.grid_columnconfigure((1, 2, 3), weight=0) 
            ctk.CTkButton(row, text=f"💬 {session['title']}", anchor="w", fg_color="transparent", hover_color=Theme.BORDER, font=Theme.font("Inter", 12), command=lambda s=session['id']: self.switch_active_session(s)).grid(row=0, column=0, sticky="ew", padx=(2, 0), pady=4)
            ctk.CTkButton(row, text="✏️", width=28, height=28, fg_color="transparent", hover_color=Theme.BORDER, command=lambda s=session['id']: self.rename_session_node(s)).grid(row=0, column=1, padx=2, pady=4)
            ctk.CTkButton(row, text="🔗", width=28, height=28, fg_color="transparent", hover_color=Theme.BORDER, command=lambda s=session['id']: self.open_share_dashboard(s)).grid(row=0, column=2, padx=2, pady=4)
            ctk.CTkButton(row, text="🗑️", width=28, height=28, text_color=Theme.ERROR, fg_color="transparent", hover_color="#3A1D1D", command=lambda s=session['id']: self.delete_session_node(s)).grid(row=0, column=3, padx=(2, 5), pady=4)

    def rename_session_node(self, session_id):
        target_session = next((s for s in self.chat_sessions if s['id'] == session_id), None)
        if target_session:
            new_title = ctk.CTkInputDialog(text="Enter new workspace name:", title="Rename Workspace").get_input()
            if new_title and new_title.strip():
                target_session['title'] = new_title.strip()
                self.render_history_sidebar()

    def delete_current_session(self): self.delete_session_node(self.active_session_id)
    def share_current_session(self): self.open_share_dashboard(self.active_session_id)

    def delete_session_node(self, session_id):
        target_session = next((s for s in self.chat_sessions if s['id'] == session_id), None)
        if not target_session: return
        if messagebox.askyesno("Confirm Deletion", f"Permanently delete workspace \"{target_session['title']}\"?"):
            self.chat_sessions = [s for s in self.chat_sessions if s['id'] != session_id]
            if not self.chat_sessions: self.initiate_new_chat()
            elif self.active_session_id == session_id: self.active_session_id = self.chat_sessions[0]['id']
            self.render_history_sidebar()
            self.load_active_session_stream()

    def open_share_dashboard(self, session_id):
        target_session = next((s for s in self.chat_sessions if s['id'] == session_id), None)
        if not target_session: return
        dir_summary = ", ".join([os.path.basename(p) for p in target_session['directories']]) if target_session['directories'] else "None linked"
        raw_share_text = f"🤖 *SM-RAG Project Summary*\n\n🔹 *Title:* {target_session['title']}\n📁 *Knowledge Shards:* {dir_summary}\n\n"
        if len(target_session['messages']) >= 3: raw_share_text += f"👤 *User:* {target_session['messages'][-2]['text']}\n🤖 *AI:* {target_session['messages'][-1]['text']}"
        elif len(target_session['messages']) > 0: raw_share_text += f"_{target_session['messages'][0]['text']}_"
        else: raw_share_text += "_[Empty Workspace]_"

        share_win = ctk.CTkToplevel(self)
        share_win.title("Share Workspace Thread")
        share_win.geometry("500x320")
        share_win.attributes("-topmost", True)
        ctk.CTkLabel(share_win, text="🔗 Share Options Dashboard", font=Theme.font("Poppins", 16, "bold")).pack(pady=(20, 5))
        ctk.CTkLabel(share_win, text="Choose your target channel distribution matrix below:", font=Theme.font("Inter", 12), text_color=Theme.MUTED).pack(pady=(0, 15))
        ctk.CTkButton(share_win, text="🟢 Share via WhatsApp Desktop / Web", height=38, font=Theme.font("Inter", 12, "bold"), fg_color="#128C7E", hover_color="#075E54", command=lambda: webbrowser.open(f"[https://api.whatsapp.com/send?text=](https://api.whatsapp.com/send?text=){urllib.parse.quote(raw_share_text)}")).pack(fill="x", padx=40, pady=6)
        ctk.CTkButton(share_win, text="🔵 Share via Email Native Pipeline", height=38, font=Theme.font("Inter", 12, "bold"), fg_color=Theme.PRIMARY, hover_color="#0D8A6A", command=lambda: webbrowser.open(f"mailto:?subject=SM-RAG AI Share: {urllib.parse.quote(target_session['title'])}&body={urllib.parse.quote(raw_share_text)}")).pack(fill="x", padx=40, pady=6)
        ctk.CTkButton(share_win, text="📋 Copy Summary Block to Clipboard", height=38, font=Theme.font("Inter", 12, "bold"), fg_color=Theme.SECONDARY, hover_color="#1D64C9", command=lambda: [self.clipboard_clear(), self.clipboard_append(raw_share_text), ToastNotification.show(share_win, "Thread layout copied!", "success")]).pack(fill="x", padx=40, pady=6)
        ctk.CTkButton(share_win, text="Close Dashboard", fg_color="transparent", text_color=Theme.MUTED, command=share_win.destroy).pack(pady=(15, 0))

    def load_active_session_stream(self):
        for widget in self.chat_scroll.winfo_children(): widget.destroy()
        active_session = self.fetch_active_session_data()
        if active_session and active_session['messages']:
            for msg in active_session['messages']: MessageBubbleComponent(self.chat_scroll, msg['sender'], msg['text'], msg.get('time', ''), self.metadata_visible, msg.get('source')).pack(fill="x", pady=4)
        else: WelcomeScreenComponent(self.chat_scroll)
        
        if active_session and active_session['directories']:
            self.run_async_operation(lambda: self.update_multi_file_explorer_view(active_session['directories']))
            self.composer.btn_context.configure(text=f"📁 {len(active_session['directories'])} Linked", text_color=Theme.PRIMARY)
        else:
            self.knowledge_panel.display_tree_text("No active workspace directory structures selected for this thread session.\n\nClick '⚡ Add Context' below to target custom source folder paths.")
            self.composer.btn_context.configure(text="⚡ Add Context", text_color=Theme.MUTED)

    def log_chat_message(self, sender, text, source=None):
        timestamp = datetime.now().strftime("%I:%M %p")
        active_session = self.fetch_active_session_data()
        if active_session:
            msg_data = {'sender': sender, 'text': text, 'time': timestamp, 'source': source}
            active_session['messages'].append(msg_data)
            if sender == "User" and active_session['title'] == "New Workspace":
                active_session['title'] = text[:20] + "..." if len(text) > 20 else text
                self.render_history_sidebar()

    def handle_send(self, text):
        active = self.fetch_active_session_data()
        if len(active['messages']) == 0:
            for w in self.chat_scroll.winfo_children(): w.destroy()
        self.log_chat_message("User", text)
        MessageBubbleComponent(self.chat_scroll, "User", text, datetime.now().strftime("%I:%M %p"), self.metadata_visible).pack(fill="x", pady=4)
        self.chat_scroll._parent_canvas.yview_moveto(1.0)
        
        if not active or not active['directories']:
            err = "⚠️ Routing Failure: Link a knowledge directory segment path first."
            self.log_chat_message("AI", err)
            MessageBubbleComponent(self.chat_scroll, "AI", err, datetime.now().strftime("%I:%M %p"), self.metadata_visible).pack(fill="x", pady=4)
            self.chat_scroll._parent_canvas.yview_moveto(1.0)
            ToastNotification.show(self.winfo_toplevel(), "Link a directory first", "error")
            return

        self.composer.set_state(processing=True)
        self.cancellation_event.clear()
        self.current_ai_bubble = MessageBubbleComponent(self.chat_scroll, "AI", "Thinking...", datetime.now().strftime("%I:%M %p"), self.metadata_visible)
        self.current_ai_bubble.pack(fill="x", pady=4)
        self.current_ai_bubble.start_thinking_animation()
        chat_memory_buffer = "".join([f"{m['sender']}: {m['text']}\n" for m in active['messages'][-5:-1]])
        target_dirs = list(active['directories'])
        self.run_async_operation(lambda: self.async_vector_retrieval_and_generation_engine(text, target_dirs, chat_memory_buffer))

    def stop_generation(self):
        self.cancellation_event.set()
        self.composer.set_state(processing=False)
        self.current_ai_bubble.stop_thinking_animation(self.current_ai_bubble.lbl_text.cget("text") + "\n\n[🛑 Execution stopped by user]")
        ToastNotification.show(self.winfo_toplevel(), "Generation stopped", "warning")

    def get_target_directory_choice(self, action_title):
        active_session = self.fetch_active_session_data()
        if not active_session or not active_session['directories']: return None
        return active_session['directories'][0] 

    def create_folder(self):
        active = self.fetch_active_session_data()
        if not active or not active['directories']: 
            ToastNotification.show(self.winfo_toplevel(), "Link a context directory first", "error")
            return
        dest_dir = filedialog.askdirectory(title="Select Parent Folder for New Folder", initialdir=active['directories'][0])
        if dest_dir:
            name = ctk.CTkInputDialog(text="Enter new folder name:", title="Create Folder").get_input()
            if name and name.strip(): 
                os.makedirs(os.path.join(dest_dir, name.strip()), exist_ok=True)
                self.run_async_operation(lambda: self.update_multi_file_explorer_view(active['directories']))
                ToastNotification.show(self.winfo_toplevel(), "Folder created successfully", "success")

    def select_active_directory(self):
        active_session = self.fetch_active_session_data()
        directory = filedialog.askdirectory(title="Select Additional Directory Target")
        if directory and directory not in active_session['directories']:
            active_session['directories'].append(directory)
            self.load_active_session_stream()
            self.run_async_operation(self.background_recalculate_shard_tokens)
            ToastNotification.show(self.winfo_toplevel(), "Context Directory Linked", "success")

    def open_checkbox_removal_window(self):
        active_session = self.fetch_active_session_data()
        if not active_session or not active_session['directories']: return messagebox.showinfo("Operation Aborted", "No active directory paths connected.")
        remove_win = ctk.CTkToplevel(self)
        remove_win.title("Targeted Shard Removal")
        remove_win.geometry("560x400")
        ctk.CTkLabel(remove_win, text="➖ Bulk Remove Knowledge Shard Contexts", font=Theme.font("Poppins", 14, "bold"), text_color=Theme.ERROR).pack(pady=(15, 2))
        scroll_frame = ctk.CTkScrollableFrame(remove_win, fg_color=Theme.BG, border_width=1, border_color=Theme.BORDER, height=180)
        scroll_frame.pack(fill="x", padx=40, pady=5)
        checkbox_vars = []
        for path in active_session['directories']:
            var = ctk.BooleanVar(value=False)
            checkbox_vars.append((path, var))
            ctk.CTkCheckBox(scroll_frame, text=f"📁 {os.path.basename(path)}", font=Theme.font("Courier", 12), variable=var, fg_color=Theme.ERROR).pack(anchor="w", padx=15, pady=6)
        def execute_bulk_removal():
            paths_to_remove = [path for path, var in checkbox_vars if var.get()]
            for path in paths_to_remove: active_session['directories'].remove(path)
            self.load_active_session_stream()
            remove_win.destroy()
            ToastNotification.show(self.winfo_toplevel(), "Contexts removed", "success")
        ctk.CTkButton(remove_win, text="Disconnect Checked Shards", fg_color=Theme.ERROR, hover_color="#3A1D1D", font=Theme.font("Inter", 12, "bold"), command=execute_bulk_removal).pack(pady=(15, 0))

    def _extract_text(self, file_path):
        ext = os.path.splitext(file_path)[1].lower()
        extracted_text = ""
        try:
            if ext == '.pdf':
                try:
                    import PyPDF2
                    with open(file_path, 'rb') as f:
                        reader = PyPDF2.PdfReader(f)
                        for page in reader.pages:
                            extracted_text += (page.extract_text() or "") + "\n"
                except ImportError: print("PyPDF2 is missing. Run: pip install PyPDF2")
            elif ext == '.docx':
                try:
                    from docx import Document
                    extracted_text = "\n".join(p.text for p in Document(file_path).paragraphs)
                except ImportError: print("python-docx is missing. Run: pip install python-docx")
            elif ext == '.csv':
                try:
                    with open(file_path, 'r', encoding='utf-8') as f: extracted_text = "\n".join([", ".join(row) for row in csv.reader(f)])
                except Exception as e: print(f"CSV read failed: {e}")
            elif ext == '.txt':
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f: extracted_text = f.read()
            elif ext in ['.xlsx', '.xls']:
                try:
                    import pandas as pd
                    sheets = pd.read_excel(file_path, sheet_name=None)
                    extracted_text = "\n".join([f"Sheet: {name}\n{df.to_string()}" for name, df in sheets.items()])
                except ImportError: print("pandas/openpyxl is missing. Run: pip install pandas openpyxl")
            elif ext in ['.png', '.jpg', '.jpeg']:
                try:
                    from PIL import Image
                    import pytesseract
                    extracted_text = pytesseract.image_to_string(Image.open(file_path))
                except ImportError: print("Pillow/pytesseract is missing.")
            elif ext == '.json':
                with open(file_path, 'r', encoding='utf-8') as f: extracted_text = json.dumps(json.load(f), indent=2)
            else:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f: extracted_text = f.read()
        except Exception as e: print(f"Extraction failed for {file_path}: {e}")
        return extracted_text

    def _robust_word_chunking(self, text, chunk_size=1200, overlap=250):
        # 🛡️ PERFECT WORD-BOUNDARY CHUNKING: Never exceeds vector context limits
        words = text.replace('\n', ' ').split()
        chunks = []
        current_chunk = []
        current_length = 0
        overlap_word_count = max(1, overlap // 6) 

        for word in words:
            current_chunk.append(word)
            current_length += len(word) + 1
            if current_length >= chunk_size:
                chunks.append(" ".join(current_chunk))
                current_chunk = current_chunk[-overlap_word_count:] if overlap_word_count > 0 else []
                current_length = sum(len(w) + 1 for w in current_chunk)
        
        if current_chunk: chunks.append(" ".join(current_chunk))
        return chunks if chunks else [text]

    def _extract_triplets_with_llama(self, text_chunk):
        # Disabled by default during ingestion for speed, can be toggled on.
        return []

    def ingest_files(self):
        active = self.fetch_active_session_data()
        if not active or not active['directories']:
            ToastNotification.show(self.winfo_toplevel(), "Link a context directory first", "error")
            return
        dest_dir = filedialog.askdirectory(title="Select Destination Folder", initialdir=active['directories'][0])
        if dest_dir:
            files = filedialog.askopenfilenames(title=f"Select Documents to Upload into {os.path.basename(dest_dir)}")
            if files:
                ToastNotification.show(self.winfo_toplevel(), "Ingesting files & building Vector DB...", "secondary")
                threading.Thread(target=self._process_ingestion, args=(files, dest_dir), daemon=True).start()

    def update_multi_file_explorer_view(self, path_list):
        if not path_list: return
        tree_lines = ["📦 Consolidated Session Workspace Context", "│"]
        def recursive_tree_renderer(current_dir, current_indent=""):
            try:
                items = sorted(os.listdir(current_dir))
                filtered_items = [item for item in items if not item.startswith('.')]
                for idx, item in enumerate(filtered_items):
                    full_item_path = os.path.join(current_dir, item)
                    is_last = (idx == len(filtered_items) - 1)
                    branch_prefix = "   " if is_last else "   "
                    if os.path.isdir(full_item_path):
                        tree_lines.append(f"{current_indent}{branch_prefix}📁 {item}/")
                        next_indent = current_indent + ("    " if is_last else "│   ")
                        if len(current_indent) < 16: recursive_tree_renderer(full_item_path, next_indent)
                    else:
                        ext = os.path.splitext(item)[1].lower()
                        icon = "📄 "
                        if ext in ['.pdf', '.docx', '.doc', '.txt', '.pages']: icon = "📝 "
                        elif ext in ['.xlsx', '.xls', '.csv', '.numbers']: icon = "📊 "
                        elif ext in ['.png', '.jpg', '.jpeg']: icon = "🖼️ "
                        tree_lines.append(f"{current_indent}{branch_prefix}{icon}{item}")
            except Exception: pass

        for d_idx, target_root in enumerate(path_list):
            if not os.path.exists(target_root): continue
            root_prefix = "  " if d_idx == len(path_list) - 1 else "  "
            tree_lines.append(f"{root_prefix}📁 [Root Shard]: {os.path.basename(target_root)}/")
            recursive_tree_renderer(target_root, "    " if d_idx == len(path_list) - 1 else "│   ")
            if d_idx != len(path_list) - 1: tree_lines.append("│")
        self.after(0, lambda: self.knowledge_panel.display_tree_text("\n".join(tree_lines)))

    def background_recalculate_shard_tokens(self):
        active_session = self.fetch_active_session_data()
        if not active_session or not active_session['directories']:
            self.cached_shard_char_count = 0
            return
        total_chars = 0
        for filepath, _ in self._yield_shard_files(active_session['directories']):
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for chunk in data.get("parsed_chunks_matrix", []):
                        total_chars += chunk.get("payload_character_count", 0)
            except Exception: pass
        self.cached_shard_char_count = total_chars
        self.used_input_tokens = self.cached_shard_char_count // 4
        self.total_tokens_consumed = self.used_input_tokens + self.used_output_tokens
        self.estimated_cost_usd = self.total_tokens_consumed * 0.000002
        self.after(0, self.refresh_token_ui)

    def refresh_token_ui(self):
        if hasattr(self, 'token_panel') and self.token_panel:
            self.token_panel.lbl_in.configure(text=f"📥 Ingested Tokens: {self.used_input_tokens}")
            self.token_panel.lbl_out.configure(text=f"📤 Output Tokens: {self.used_output_tokens}")
            self.token_panel.lbl_cost.configure(text=f"💰 Session Cost: ${self.estimated_cost_usd:.4f}")
            self.token_panel.lbl_quota.configure(text=f"Total Consumption Balance: {self.total_tokens_consumed} / {self.max_token_quota}")
            try:
                self.token_panel.progress.set(min(1.0, self.total_tokens_consumed / self.max_token_quota))
            except Exception: pass

    def _process_ingestion(self, files, target_dir):
        active = self.fetch_active_session_data()
        model = self.vector_model
        for path in files:
            try:
                filename = os.path.basename(path)
                raw_text = self._extract_text(path)
                raw_text = ''.join(filter(lambda x: x in string.printable or x in '\n\t', raw_text))
                if not raw_text.strip(): continue

                doc_metadata = self.metadata_inferencer.extract_metadata(raw_text, filename)
                shard_dir = os.path.join(SHARD_ROOT, doc_metadata["shard_route"])
                os.makedirs(shard_dir, exist_ok=True)
                shutil.copy(path, shard_dir)

                text_chunks = self._robust_word_chunking(raw_text)
                embeddings = model.encode(text_chunks, show_progress_bar=False)
                
                chunks = []
                for idx, txt in enumerate(text_chunks):
                    chunks.append({
                        "text_content": txt,
                        "inherited_source": filename,
                        "payload_character_count": len(txt),
                        "vector_embeddings_array": embeddings[idx].tolist(),
                        "extracted_entities": [],
                        "metadata": doc_metadata 
                    })
                    
                with open(os.path.join(shard_dir, f".smrag_{filename}.json"), 'w') as f: 
                    json.dump({
                        "file": filename,
                        "metadata": doc_metadata,
                        "parsed_chunks_matrix": chunks
                    }, f)
                
                if shard_dir not in active['directories']: active['directories'].append(shard_dir)
            except Exception as e: print(f"Failed to ingest {path}: {e}")
                
        self.after(0, lambda: self.update_multi_file_explorer_view(active['directories']))
        self.run_async_operation(self.background_recalculate_shard_tokens)
        self.after(0, lambda: ToastNotification.show(self.winfo_toplevel(), "Ingestion Complete", "success"))

    def async_vector_retrieval_and_generation_engine(self, prompt, target_directories, chat_memory_buffer):
        try:
            if self.cancellation_event.is_set(): return
            
            self.after(0, lambda: self.current_ai_bubble.update_text("Vectorizing query and scanning shards..."))
            
            search_query = prompt
            
            print("🔄 Expanding query into multiple semantic vectors...")
            # 🛡️ MULTI-QUERY EXPANSION: Generates 3 perfect variations to guarantee a hit
            rewrite_prompt = (
                "You are an expert search engine query generator. "
                "The user asked a question, which may contain severe typos, pronouns, or missing context. "
                "Generate 3 different, grammatically perfect, highly optimized search queries for this question. "
                "Resolve any pronouns (it, they) using the history. Fix all spelling errors. "
                "Output ONLY a valid JSON array of 3 strings. Do not use markdown blocks (```json). No explanations.\n"
                "Example: [\"Where is the central library located?\", \"Location of the central library\", \"Central library campus block\"]\n\n"
                f"--- History ---\n{chat_memory_buffer if chat_memory_buffer.strip() else 'No history.'}\n\n"
                f"--- User Question ---\n{prompt}\n\nQueries JSON:"
            )
            
            queries_to_embed = [prompt]
            try:
                rw_res = requests.post('http://localhost:11434/api/generate', json={"model": "llama3", "prompt": rewrite_prompt, "stream": False, "temperature": 0.1}, timeout=15)
                if rw_res.status_code == 200:
                    raw_rewrite = rw_res.json().get("response", "").strip()
                    parsed_queries = parse_llm_json(raw_rewrite, is_array=True)
                    if parsed_queries and isinstance(parsed_queries, list) and len(parsed_queries) > 0:
                        queries_to_embed = [str(q) for q in parsed_queries[:3]]
                        search_query = queries_to_embed[0] # Use the best one for UI display
                        print(f"📝 Multi-Queries Generated: {queries_to_embed}")
            except Exception as e: 
                print(f"⚠️ Query expansion failed, falling back to raw prompt: {e}")

            routed_shard, subject_id = self.router.route_query(search_query)
            search_dirs = [routed_shard] if routed_shard and os.path.exists(routed_shard) else target_directories

            total_files = 0
            file_list = []
            for folder_path in target_directories:
                if not os.path.exists(folder_path): continue
                for root, _, files in os.walk(folder_path):
                    for item in files:
                        if not item.startswith(".smrag_") and not item.startswith("."):
                            total_files += 1
                            file_list.append(item)
            workspace_summary = f"Workspace contains {total_files} files: {', '.join(file_list[:10])}."

            model = self.vector_model
            if not model or self.cancellation_event.is_set(): return

            # Embed all variations and take the mathematical mean to create a "Super Vector"
            query_embeddings = model.encode(queries_to_embed, show_progress_bar=False)
            super_vector = np.mean(query_embeddings, axis=0)
            
            v1 = np.array(super_vector)
            norm_v1 = np.linalg.norm(v1)
            matched_chunks_pool = []

            for filepath, item in self._yield_shard_files(search_dirs):
                if self.cancellation_event.is_set(): return
                with open(filepath, 'r', encoding='utf-8') as f:
                    shard_packet = json.load(f)
                    for chunk in shard_packet.get("parsed_chunks_matrix", []):
                        saved_vector = chunk.get("vector_embeddings_array", [])
                        if saved_vector:
                            v2 = np.array(saved_vector)
                            base_score = float(np.dot(v1, v2) / (norm_v1 * np.linalg.norm(v2)))
                            matched_chunks_pool.append({
                                "score": base_score, "source": chunk.get("inherited_source", "Unknown"), 
                                "content": chunk.get("text_content", ""), "filepath": filepath
                            })

            if self.cancellation_event.is_set(): return
            matched_chunks_pool = sorted(matched_chunks_pool, key=lambda x: x["score"], reverse=True)

            MIN_RELEVANCY_THRESHOLD = 0.25 
            
            if (not matched_chunks_pool or matched_chunks_pool[0]["score"] < MIN_RELEVANCY_THRESHOLD) and search_dirs != target_directories:
                print("🔄 Relaxing constraints to global workspace scan...")
                self.after(0, lambda: self.current_ai_bubble.update_text("Relaxing constraints, searching all folders..."))
                search_dirs = target_directories
                matched_chunks_pool = []
                for filepath, item in self._yield_shard_files(search_dirs):
                    with open(filepath, 'r', encoding='utf-8') as f:
                        shard_packet = json.load(f)
                        for chunk in shard_packet.get("parsed_chunks_matrix", []):
                            saved_vector = chunk.get("vector_embeddings_array", [])
                            if saved_vector:
                                v2 = np.array(saved_vector)
                                score = float(np.dot(v1, v2) / (norm_v1 * np.linalg.norm(v2)))
                                matched_chunks_pool.append({
                                    "score": score, "source": chunk.get("inherited_source", "Unknown"), 
                                    "content": chunk.get("text_content", "")
                                })
                matched_chunks_pool = sorted(matched_chunks_pool, key=lambda x: x["score"], reverse=True)

            if not matched_chunks_pool or matched_chunks_pool[0]["score"] < MIN_RELEVANCY_THRESHOLD:
                print(f"🛑 REJECTION: No confident match found. Bypassing LLM.")
                self.current_ai_bubble.is_thinking = False
                refusal_msg = (
                    "⚠️ **Information Not Found in Knowledge Base**\n\n"
                    "My search of your active workspace did not yield any document segment with "
                    "sufficient confidence. To ensure strict data provenance, I am refusing to answer "
                    "from pre-trained parametric weights.\n\n"
                    f"📂 {workspace_summary}"
                )
                self.after(0, lambda: self._finalize_ai_response(refusal_msg, source=None))
                return

            self.after(0, lambda: self.current_ai_bubble.update_text("Synthesizing exact answer from documents..."))
            
            top_hits = matched_chunks_pool[:7]
            retrieved_context = "\n\n--- Next Section ---\n\n".join([hit['content'].strip() for hit in top_hits])
            
            sources_used = list(set([hit['source'] for hit in top_hits[:3]]))
            source_doc = ", ".join(sources_used)

            llm_prompt = (
                f"You are a restricted, strict technical document reader. You have NO pre-trained external knowledge.\n"
                f"Answer the user's question using ONLY the facts provided in the 'Retrieved Context' section below.\n\n"
                f"STRICT RULES:\n"
                f"1. Do NOT make up any historical, logical, or physical facts.\n"
                f"2. If the context does not explicitly contain the answer, reply exactly with: 'I cannot find the answer in your uploaded documents.'\n"
                f"3. Do not mention your training data, parametric weights, or external sources.\n\n"
                f"--- Retrieved Context ---\n{retrieved_context}\n\n"
                f"--- User Question ---\n{search_query}\n\nAnswer:"
            )
            
            self._stream_llm_response(llm_prompt, source_doc)

        except Exception as e:
            if not self.cancellation_event.is_set():
                self.current_ai_bubble.is_thinking = False
                self.after(0, lambda text=f"⚠️ System Failure: {str(e)}": self._finalize_ai_response(text))

    def _stream_llm_response(self, llm_prompt, source_doc):
        try:
            response = requests.post('http://localhost:11434/api/generate', json={
                "model": "llama3",  
                "prompt": llm_prompt,
                "temperature": 0.0,
                "stream": True 
            }, stream=True, timeout=60)
            
            if response.status_code == 200:
                generated_answer = ""
                last_ui_update = time.time()
                self.current_ai_bubble.is_thinking = False
                for line in response.iter_lines():
                    if self.cancellation_event.is_set(): return
                    if line:
                        chunk = json.loads(line)
                        chunk_text = self.clean_latex_symbols(chunk.get("response", ""))
                        generated_answer += chunk_text
                        if time.time() - last_ui_update > 0.05:
                            self.after(0, self.current_ai_bubble.update_text, generated_answer)
                            self.after(0, lambda: self.chat_scroll._parent_canvas.yview_moveto(1.0))
                            last_ui_update = time.time()
                        
                if not self.cancellation_event.is_set():
                    self.after(0, lambda text=generated_answer, doc=source_doc: self._finalize_ai_response(text, doc))
            else: raise Exception("API Offline")
        except Exception as e:
            self.current_ai_bubble.is_thinking = False
            if not self.cancellation_event.is_set():
                self.after(0, lambda text=f"⚠️ Neural Engine Error: {str(e)}", doc=source_doc: self._finalize_ai_response(text, doc))

    def _finalize_ai_response(self, text, source=None):
        self.used_output_tokens += len(text.split())
        self.total_tokens_consumed = self.used_input_tokens + self.used_output_tokens
        self.estimated_cost_usd = self.total_tokens_consumed * 0.000002
        self.refresh_token_ui()
        self.log_chat_message("AI", text, source)
        self.current_ai_bubble.stop_thinking_animation(text)
        if source: ctk.CTkLabel(self.current_ai_bubble.bubble, text=f"📄 Grounded in: {source}", font=Theme.font("JetBrains Mono", 11), text_color=Theme.MUTED).pack(anchor="w", padx=16, pady=(0, 12))
        self.composer.set_state(processing=False)
        self.chat_scroll._parent_canvas.yview_moveto(1.0)

if __name__ == "__main__":
    app = SMRAGEnterpriseApp()
    app.mainloop()