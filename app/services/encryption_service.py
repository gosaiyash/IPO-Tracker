"""
Encryption Service for Personal IPO Allotment Tracker.
Implements:
- AES-256-GCM authenticated encryption (cryptography.hazmat)
- 96-bit random nonce per encryption
- Native Windows DPAPI (CryptProtectData/CryptUnprotectData) for master key & HMAC secret
- Fail-closed behavior (will never overwrite existing keys or guess keys)
- Keyed HMAC-SHA256 fingerprint for duplicate detection
- PAN format validation and masking
"""
import os
import re
import hmac
import hashlib
import platform
import ctypes
from ctypes import wintypes
from pathlib import Path
from typing import Tuple
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from app.config import settings

PAN_REGEX = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]{1}$")

class DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ('cbData', wintypes.DWORD),
        ('pbData', ctypes.POINTER(ctypes.c_byte))
    ]

def _dpapi_protect(data: bytes, description: str = "IPO_Tracker_Secret") -> bytes:
    """Protect data using Windows DPAPI (CryptProtectData)."""
    if platform.system() != "Windows":
        # Non-windows fallback (e.g., CI testing)
        return b"NON_WIN:" + data
        
    data_in = DATA_BLOB(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_byte)))
    data_out = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(data_in),
        description,
        None,
        None,
        None,
        0,
        ctypes.byref(data_out)
    ):
        raise RuntimeError("Windows DPAPI CryptProtectData failed.")
    
    protected_bytes = ctypes.string_at(data_out.pbData, data_out.cbData)
    ctypes.windll.kernel32.LocalFree(data_out.pbData)
    return protected_bytes

def _dpapi_unprotect(data: bytes) -> bytes:
    """Unprotect data using Windows DPAPI (CryptUnprotectData)."""
    if platform.system() != "Windows" or data.startswith(b"NON_WIN:"):
        return data.replace(b"NON_WIN:", b"", 1)
        
    data_in = DATA_BLOB(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_byte)))
    data_out = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(data_in),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(data_out)
    ):
        raise RuntimeError("Windows DPAPI CryptUnprotectData failed. Invalid key or unauthorized user context.")
        
    unprotected_bytes = ctypes.string_at(data_out.pbData, data_out.cbData)
    ctypes.windll.kernel32.LocalFree(data_out.pbData)
    return unprotected_bytes


class KeyInitializationError(Exception):
    """Raised when encryption key is missing or corrupted and fail-closed applies."""
    pass


class EncryptionService:
    def __init__(self, master_key_file: Path = None, hmac_key_file: Path = None):
        self.master_key_file = master_key_file or settings.master_key_file
        self.hmac_key_file = hmac_key_file or settings.hmac_key_file
        self._master_key: bytes = None
        self._hmac_key: bytes = None
        self._aesgcm: AESGCM = None
        
    def initialize_keys(self, allow_create: bool = True):
        """
        Load or create protected keys.
        If allow_create is False (runtime checks) and key is missing, raise KeyInitializationError.
        """
        # Master Key for AES-256-GCM
        if self.master_key_file.exists():
            try:
                raw_protected = self.master_key_file.read_bytes()
                self._master_key = _dpapi_unprotect(raw_protected)
                if len(self._master_key) != 32:
                    raise ValueError("Master key length is invalid (must be 32 bytes).")
            except Exception as e:
                raise KeyInitializationError(f"Failed to decrypt master key: {e}. Refusing to proceed (fail-closed).")
        else:
            if not allow_create:
                raise KeyInitializationError("Master encryption key file not found. System is locked.")
            self._master_key = os.urandom(32)
            protected = _dpapi_protect(self._master_key, "IPO_Master_Key")
            self.master_key_file.write_bytes(protected)
            
        # HMAC Key for duplicate detection
        if self.hmac_key_file.exists():
            try:
                raw_protected = self.hmac_key_file.read_bytes()
                self._hmac_key = _dpapi_unprotect(raw_protected)
                if len(self._hmac_key) != 32:
                    raise ValueError("HMAC key length is invalid (must be 32 bytes).")
            except Exception as e:
                raise KeyInitializationError(f"Failed to decrypt HMAC key: {e}. Refusing to proceed (fail-closed).")
        else:
            if not allow_create:
                raise KeyInitializationError("HMAC key file not found. System is locked.")
            self._hmac_key = os.urandom(32)
            protected = _dpapi_protect(self._hmac_key, "IPO_HMAC_Key")
            self.hmac_key_file.write_bytes(protected)
            
        self._aesgcm = AESGCM(self._master_key)

    @property
    def aesgcm(self) -> AESGCM:
        if self._aesgcm is None:
            self.initialize_keys(allow_create=True)
        return self._aesgcm

    @property
    def hmac_key(self) -> bytes:
        if self._hmac_key is None:
            self.initialize_keys(allow_create=True)
        return self._hmac_key

    @staticmethod
    def validate_pan(pan: str) -> str:
        """Normalize and validate Indian PAN format (5 letters + 4 digits + 1 letter)."""
        if not pan or not isinstance(pan, str):
            raise ValueError("PAN must be a non-empty string.")
        normalized = pan.strip().upper()
        if not PAN_REGEX.match(normalized):
            raise ValueError("Invalid PAN format. Must be 5 uppercase letters, 4 digits, and 1 uppercase letter (e.g. ABCDE1234F).")
        return normalized

    @staticmethod
    def mask_pan(pan: str) -> str:
        """
        Mask PAN for safe display: ABCDE••••F.
        Keeps first 5 chars, masks middle 4 chars, keeps last char.
        """
        norm = EncryptionService.validate_pan(pan)
        return f"{norm[:5]}••••{norm[-1]}"

    def compute_fingerprint(self, pan: str) -> str:
        """Generate keyed HMAC-SHA256 fingerprint for duplicate detection."""
        norm = self.validate_pan(pan)
        return hmac.new(self.hmac_key, norm.encode("utf-8"), hashlib.sha256).hexdigest()

    def encrypt_pan(self, pan: str) -> Tuple[str, str, str]:
        """
        Encrypt a PAN using AES-256-GCM.
        Returns (encrypted_pan_string, pan_fingerprint, masked_pan).
        Format: v1:<nonce_hex>:<ciphertext_and_tag_hex>
        """
        norm = self.validate_pan(pan)
        fingerprint = self.compute_fingerprint(norm)
        masked = self.mask_pan(norm)
        
        # 96-bit (12 bytes) nonce
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, norm.encode("utf-8"), None)
        
        encrypted_str = f"v1:{nonce.hex()}:{ciphertext.hex()}"
        return encrypted_str, fingerprint, masked

    def decrypt_pan(self, encrypted_pan_str: str) -> str:
        """
        Decrypt an encrypted PAN.
        Format must be v1:<nonce_hex>:<ciphertext_hex>.
        """
        if not encrypted_pan_str or not encrypted_pan_str.startswith("v1:"):
            raise ValueError("Unsupported or invalid encryption format.")
        
        parts = encrypted_pan_str.split(":")
        if len(parts) != 3:
            raise ValueError("Malformed encrypted PAN payload.")
            
        version, nonce_hex, ciphertext_hex = parts
        try:
            nonce = bytes.fromhex(nonce_hex)
            ciphertext = bytes.fromhex(ciphertext_hex)
            plaintext_bytes = self.aesgcm.decrypt(nonce, ciphertext, None)
            decrypted = plaintext_bytes.decode("utf-8")
            return self.validate_pan(decrypted)
        except Exception as e:
            raise ValueError("Decryption failed. Data might be corrupted or key mismatch.")

# Global instance
encryption_service = EncryptionService()
