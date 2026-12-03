"""
supabase_client.py
Modul Koneksi REST API Supabase untuk AljabarKu (RMT)
Menyimpan data registrasi siswa, konfigurasi guru/token, dan log aktivitas RMT
secara permanen di PostgreSQL Supabase tanpa ketergantungan library berat.
"""

import os
import json
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import streamlit as st


def ambil_kredensial_supabase() -> Tuple[str, str]:
    """Mengambil SUPABASE_URL dan SUPABASE_KEY dari st.secrets atau os.environ."""
    url = ""
    key = ""

    try:
        if "SUPABASE_URL" in st.secrets:
            url = str(st.secrets["SUPABASE_URL"]).strip()
        if "SUPABASE_KEY" in st.secrets:
            key = str(st.secrets["SUPABASE_KEY"]).strip()
    except Exception:
        pass

    if not url:
        url = os.environ.get("SUPABASE_URL", "").strip()
    if not key:
        key = os.environ.get("SUPABASE_KEY", "").strip()

    # Abaikan nilai placeholder bawaan
    if "PROYEK_ANDA" in url or not url.startswith("http"):
        url = ""
    if "MASUKKAN_" in key:
        key = ""

    return url.rstrip("/"), key


def supabase_aktif() -> bool:
    """Mengembalikan True jika kredensial Supabase sudah dikonfigurasi."""
    url, key = ambil_kredensial_supabase()
    return bool(url and key)


def _supabase_request(
    method: str,
    endpoint: str,
    payload: Optional[Any] = None,
    params: Optional[Dict[str, str]] = None,
    extra_headers: Optional[Dict[str, str]] = None,
) -> Any:
    """Helper HTTP REST (PostgREST) ke Supabase."""
    base_url, api_key = ambil_kredensial_supabase()
    if not base_url or not api_key:
        raise ValueError("Kredensial SUPABASE_URL dan SUPABASE_KEY belum dikonfigurasi.")

    full_url = f"{base_url}/rest/v1/{endpoint.lstrip('/')}"
    if params:
        full_url += "?" + urllib.parse.urlencode(params)

    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)

    data_bytes = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(full_url, data=data_bytes, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read().decode("utf-8").strip()
            if not raw:
                return None
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Supabase HTTP {e.code}: {err_body}")
    except Exception as e:
        raise RuntimeError(f"Gagal terhubung ke Supabase: {str(e)}")


def uji_koneksi_supabase() -> Tuple[bool, str]:
    """Menguji apakah koneksi dan tabel dasar Supabase sudah siap dipakai."""
    if not supabase_aktif():
        return False, "SUPABASE_URL atau SUPABASE_KEY belum diisi."
    try:
        _supabase_request(
            "GET",
            "siswa_registrasi",
            params={"select": "id", "limit": "1"},
        )
        return True, "Terhubung ke Supabase PostgreSQL"
    except Exception as e:
        return False, str(e)


# -----------------------------------------------------------------------------
# 1. KONFIGURASI GURU (token_aktif & pin_guru)
# -----------------------------------------------------------------------------
def ambil_konfigurasi_supabase() -> Optional[Dict[str, str]]:
    """Membaca token_aktif dan pin_guru dari tabel konfigurasi_guru."""
    if not supabase_aktif():
        return None
    try:
        rows = _supabase_request(
            "GET",
            "konfigurasi_guru",
            params={"id": "eq.1", "select": "token_aktif,pin_guru"},
        )
        if isinstance(rows, list) and len(rows) > 0:
            row = rows[0]
            return {
                "token_aktif": str(row.get("token_aktif", "")).strip().upper(),
                "pin_guru": str(row.get("pin_guru", "")).strip(),
            }
    except Exception:
        return None
    return None


def simpan_konfigurasi_supabase(token_baru: str, pin_baru: str) -> bool:
    """Menyimpan/memperbarui token_aktif dan pin_guru ke Supabase (upsert id=1)."""
    if not supabase_aktif():
        return False
    payload = {
        "id": 1,
        "token_aktif": token_baru.strip().upper(),
        "pin_guru": pin_baru.strip(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    _supabase_request(
        "POST",
        "konfigurasi_guru",
        payload=payload,
        params={"on_conflict": "id"},
        extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
    )
    return True


# -----------------------------------------------------------------------------
# 2. DATA REGISTRASI SISWA
# -----------------------------------------------------------------------------
def simpan_registrasi_siswa_supabase(
    nama: str, kelas: str, sekolah: str, absen: str, pemahaman: str
) -> bool:
    """Menyimpan data registrasi siswa baru ke tabel siswa_registrasi."""
    if not supabase_aktif():
        return False
    payload = {
        "waktu_registrasi": datetime.now(timezone.utc).isoformat(),
        "nama_siswa": nama.strip(),
        "kelas": kelas.strip(),
        "asal_sekolah": sekolah.strip(),
        "no_absen": absen.strip(),
        "pemahaman_awal": pemahaman.strip(),
    }
    _supabase_request(
        "POST",
        "siswa_registrasi",
        payload=payload,
        extra_headers={"Prefer": "return=minimal"},
    )
    return True


def ambil_semua_siswa_supabase() -> List[Dict[str, Any]]:
    """Mengambil seluruh data registrasi siswa dari Supabase (terbaru di atas)."""
    if not supabase_aktif():
        return []
    rows = _supabase_request(
        "GET",
        "siswa_registrasi",
        params={
            "select": "waktu_registrasi,nama_siswa,kelas,asal_sekolah,no_absen,pemahaman_awal",
            "order": "id.desc",
        },
    )
    if not isinstance(rows, list):
        return []
    # Ubah nama kolom ke format rapi yang konsisten dengan rekap CSV
    hasil = []
    for r in rows:
        hasil.append({
            "Waktu_Registrasi": str(r.get("waktu_registrasi", ""))[:19].replace("T", " "),
            "Nama_Siswa": r.get("nama_siswa", ""),
            "Kelas": r.get("kelas", ""),
            "Asal_Sekolah": r.get("asal_sekolah", ""),
            "No_Absen": r.get("no_absen", ""),
            "Pemahaman_Awal": r.get("pemahaman_awal", ""),
        })
    return hasil


def hapus_semua_siswa_supabase() -> bool:
    """Menghapus semua baris registrasi siswa di Supabase."""
    if not supabase_aktif():
        return False
    _supabase_request(
        "DELETE",
        "siswa_registrasi",
        params={"id": "gt.0"},
        extra_headers={"Prefer": "return=minimal"},
    )
    return True


# -----------------------------------------------------------------------------
# 3. LOG AKTIVITAS & PENALARAN RMT SISWA
# -----------------------------------------------------------------------------
def catat_aktivitas_rmt(
    nama_siswa: str,
    kelas: str,
    asal_sekolah: str,
    jenis_aktivitas: str,
    topik: str,
    input_siswa: str,
    hasil_atau_respon: str,
) -> bool:
    """Mencatat aktivitas belajar/kuis/chat AI siswa ke tabel aktivitas_rmt (non-blocking)."""
    if not supabase_aktif():
        return False
    try:
        payload = {
            "waktu_aktivitas": datetime.now(timezone.utc).isoformat(),
            "nama_siswa": (nama_siswa or "Anonim").strip(),
            "kelas": (kelas or "-").strip(),
            "asal_sekolah": (asal_sekolah or "-").strip(),
            "jenis_aktivitas": jenis_aktivitas.strip(),
            "topik": topik.strip(),
            "input_siswa": str(input_siswa)[:1000],
            "hasil_atau_respon": str(hasil_atau_respon)[:2000],
        }
        _supabase_request(
            "POST",
            "aktivitas_rmt",
            payload=payload,
            extra_headers={"Prefer": "return=minimal"},
        )
        return True
    except Exception:
        # Jangan mengganggu proses belajar siswa jika pencatatan latar belakang gagal
        return False


def ambil_aktivitas_rmt_supabase(limit: int = 200) -> List[Dict[str, Any]]:
    """Mengambil log aktivitas RMT siswa dari Supabase."""
    if not supabase_aktif():
        return []
    rows = _supabase_request(
        "GET",
        "aktivitas_rmt",
        params={
            "select": "waktu_aktivitas,nama_siswa,kelas,asal_sekolah,jenis_aktivitas,topik,input_siswa,hasil_atau_respon",
            "order": "id.desc",
            "limit": str(limit),
        },
    )
    if not isinstance(rows, list):
        return []
    hasil = []
    for r in rows:
        hasil.append({
            "Waktu": str(r.get("waktu_aktivitas", ""))[:19].replace("T", " "),
            "Nama_Siswa": r.get("nama_siswa", ""),
            "Kelas": r.get("kelas", ""),
            "Asal_Sekolah": r.get("asal_sekolah", ""),
            "Jenis": r.get("jenis_aktivitas", ""),
            "Topik": r.get("topik", ""),
            "Input_Siswa": r.get("input_siswa", ""),
            "Hasil_atau_Respon": r.get("hasil_atau_respon", ""),
        })
    return hasil


def hapus_semua_aktivitas_supabase() -> bool:
    """Menghapus semua log aktivitas RMT di Supabase."""
    if not supabase_aktif():
        return False
    _supabase_request(
        "DELETE",
        "aktivitas_rmt",
        params={"id": "gt.0"},
        extra_headers={"Prefer": "return=minimal"},
    )
    return True
