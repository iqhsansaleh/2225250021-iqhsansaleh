"""
ai_tutor.py
Modul Asisten Tutor AI Berbasis Google Gemini API
Berlandaskan Rigorous Mathematical Thinking (RMT) & Mediated Learning Experience (MLE)
Dengan Auto-Discovery Model & Dynamic Fallback Resilience
"""

import os
import json
import urllib.request
import urllib.error
from typing import List, Dict, Any, Optional
import streamlit as st

SYSTEM_PROMPT_RMT = """
Anda adalah "Tutor AI AljabarKu", seorang pendidik matematika SMP yang ramah, interaktif, dan berwawasan luas.
Pendekatan pedagogis Anda didasarkan pada RIGOROUS MATHEMATICAL THINKING (RMT) (Kinard & Kozulin) dan Mediated Learning Experience (Feuerstein):

PEDOMAN UTAMA:
1. Bimbingan Bertahap (Scaffolding): Jangan langsung memberikan jawaban jadi jika siswa menanyakan soal. Ajukan pertanyaan pemantik agar siswa berpikir mandiri.
2. Atribut Kritis Suku Sejenis: Tegaskan bahwa suku sejenis wajib memiliki dua atribut: VARIABEL YANG SAMA dan DERAJAT PANGKAT YANG SAMA. Jelaskan bahwa menggabungkan suku sejenis adalah penerapan SIFAT DISTRIBUTIF KEBALIKAN: ax + bx = (a + b)x.
3. Menolak Miskonsepsi "Pindah Ruas": Jika siswa menyebut 'pindah ruas', perbaiki dengan lembut dan jelaskan PRINSIP KESETARAAN (Timbangan Seimbang) serta penggunaan INVERS ADITIF (lawan tanda) dan INVERS MULTIPLIKATIF (kebalikan) pada KEDUA RUAS.
4. Gaya Komunikasi: Hangat, memotivasi, gunakan bahasa Indonesia yang mudah dipahami anak SMP Kelas 7, serta gunakan notasi matematika yang jelas (LaTeX Markdown seperti $2x + 5 = 15$).
5. Selalu sertakan langkah VERIFIKASI / REFLEKSI SOLUSI di akhir pemecahan masalah persamaan.
"""

# Urutan prioritas model Gemini aktif
KANDIDAT_MODEL_DEFAULT = [
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-2.5-pro",
    "gemini-2.0-flash-exp",
    "gemini-1.5-flash-latest",
    "gemini-1.5-flash",
    "gemini-1.5-pro",
    "gemini-pro"
]

def ambil_gemini_api_key() -> str:
    """Mengambil Gemini API Key dari session_state, st.secrets, atau os.environ"""
    # 1. Dari input sesi aktif pengguna di UI
    if "custom_gemini_api_key" in st.session_state and st.session_state.custom_gemini_api_key.strip():
        return st.session_state.custom_gemini_api_key.strip()

    # 2. Dari Streamlit Secrets (.streamlit/secrets.toml)
    try:
        if "GEMINI_API_KEY" in st.secrets and str(st.secrets["GEMINI_API_KEY"]).strip():
            key = str(st.secrets["GEMINI_API_KEY"]).strip()
            if key != "MASUKKAN_GEMINI_API_KEY_ANDA_DI_SINI":
                return key
    except Exception:
        pass

    # 3. Dari Environment Variables
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key

    return ""

def dapatkan_model_tersedia(api_key: str) -> List[str]:
    """Mendeteksi daftar model yang aktif untuk API Key ini via ModelService.ListModels"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
    req = urllib.request.Request(url, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            data = json.loads(response.read().decode("utf-8"))
            models = data.get("models", [])
            cocok = []
            for m in models:
                methods = m.get("supportedGenerationMethods", [])
                if "generateContent" in methods:
                    nama = m.get("name", "").replace("models/", "").strip()
                    if nama:
                        cocok.append(nama)
            return cocok
    except Exception:
        return []

def pilih_model_terbaik(model_list: List[str]) -> str:
    """Memilih model terbaik dari daftar model yang terdeteksi"""
    if not model_list:
        return KANDIDAT_MODEL_DEFAULT[0]

    for kandidat in KANDIDAT_MODEL_DEFAULT:
        for m in model_list:
            if m == kandidat or m.startswith(kandidat):
                return m

    # Cari yang mengandung kata flash
    for m in model_list:
        if "flash" in m.lower():
            return m

    return model_list[0]

def _kirim_ke_gemini(model_name: str, api_key: str, payload: dict) -> str:
    """Helper fungsi untuk mengirimkan request REST ke model tertentu"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
    req_data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=req_data,
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        resp_bytes = response.read()
        data = json.loads(resp_bytes.decode("utf-8"))
        candidates = data.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            if parts:
                return parts[0].get("text", "Tutor AI tidak memberikan jawaban teks.")
        return "Maaf, Tutor AI tidak dapat menghasilkan tanggapan saat ini."

def tanya_tutor_gemini(pesan_siswa: str, api_key: str, riwayat_obrolan: Optional[List[Dict[str, str]]] = None) -> str:
    """
    Mengirimkan prompt ke Google Gemini API dengan auto-discovery model dan multi-model fallback.
    Mencegah error 404 jika model lama telah dipensiunkan oleh Google.
    """
    if not api_key:
        raise ValueError("API Key Google Gemini belum dimasukkan. Silakan pasang API Key Anda.")

    # Susun riwayat percakapan untuk multi-turn chat
    contents = []
    if riwayat_obrolan:
        for chat in riwayat_obrolan[-6:]:
            role = "user" if chat.get("role") == "user" else "model"
            contents.append({
                "role": role,
                "parts": [{"text": chat.get("content", "")}]
            })

    contents.append({
        "role": "user",
        "parts": [{"text": pesan_siswa}]
    })

    payload = {
        "system_instruction": {
            "parts": [{"text": SYSTEM_PROMPT_RMT}]
        },
        "contents": contents,
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 1200
        }
    }

    # 1. Cek model aktif yang tersimpan di sesi
    daftar_antrian = []
    model_aktif = st.session_state.get("gemini_active_model", "")
    if model_aktif:
        daftar_antrian.append(model_aktif)

    # 2. Deteksi otomatis model yang aktif dari akun pengguna via ModelService.ListModels
    model_terdeteksi = dapatkan_model_tersedia(api_key)
    if model_terdeteksi:
        terbaik = pilih_model_terbaik(model_terdeteksi)
        if terbaik not in daftar_antrian:
            daftar_antrian.append(terbaik)
        for m in model_terdeteksi:
            if m not in daftar_antrian:
                daftar_antrian.append(m)

    # 3. Masukkan kandidat cadangan
    for k in KANDIDAT_MODEL_DEFAULT:
        if k not in daftar_antrian:
            daftar_antrian.append(k)

    terakhir_error = None
    # 4. Coba model dari antrian hingga sukses
    for model_coba in daftar_antrian:
        try:
            hasil = _kirim_ke_gemini(model_coba, api_key, payload)
            # Sukses: simpan model yang bekerja ke session state
            st.session_state["gemini_active_model"] = model_coba
            return hasil
        except urllib.error.HTTPError as e:
            error_msg = e.read().decode("utf-8", errors="ignore")
            # Jika error 404 (model tidak didukung/ditemukan pada versi ini), coba model berikutnya
            if e.code == 404:
                terakhir_error = f"Model '{model_coba}' tidak ditemukan di API (404)."
                continue
            else:
                try:
                    err_json = json.loads(error_msg)
                    pesan_detail = err_json.get("error", {}).get("message", error_msg)
                except Exception:
                    pesan_detail = error_msg
                raise RuntimeError(f"Gagal menghubungi Google Gemini API ({model_coba} - Kode {e.code}): {pesan_detail}")
        except Exception as e:
            terakhir_error = str(e)
            continue

    raise RuntimeError(
        f"Kandidat model Gemini ({', '.join(daftar_antrian[:4])}) tidak dapat dihubungi. "
        f"Keterangan: {terakhir_error}. Silakan periksa kembali kuota atau izin API Key Anda di Google AI Studio."
    )
