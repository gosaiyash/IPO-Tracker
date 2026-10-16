"""
Unit tests for PAN encryption, formatting, HMAC fingerprinting, and security.
"""
import pytest
from app.services.encryption_service import EncryptionService, KeyInitializationError

def test_pan_validation():
    # Valid formats
    assert EncryptionService.validate_pan("ABCDE1234F") == "ABCDE1234F"
    assert EncryptionService.validate_pan("  abcde1234f  ") == "ABCDE1234F"
    
    # Invalid formats
    with pytest.raises(ValueError):
        EncryptionService.validate_pan("ABC1234F")
    with pytest.raises(ValueError):
        EncryptionService.validate_pan("ABCDE12345")
    with pytest.raises(ValueError):
        EncryptionService.validate_pan("12345ABCDE")
    with pytest.raises(ValueError):
        EncryptionService.validate_pan("")

def test_pan_masking():
    assert EncryptionService.mask_pan("ABCDE1234F") == "ABCDE••••F"
    assert EncryptionService.mask_pan("ZZZZZ9999Z") == "ZZZZZ••••Z"

def test_encryption_roundtrip(tmp_path):
    master_key_file = tmp_path / "master.key.dpapi"
    hmac_key_file = tmp_path / "hmac.key.dpapi"
    svc = EncryptionService(master_key_file, hmac_key_file)
    svc.initialize_keys(allow_create=True)
    
    pan = "ABCDE1234F"
    encrypted_str, fingerprint, masked = svc.encrypt_pan(pan)
    
    assert encrypted_str.startswith("v1:")
    assert masked == "ABCDE••••F"
    assert pan not in encrypted_str
    
    decrypted = svc.decrypt_pan(encrypted_str)
    assert decrypted == pan

def test_nonce_uniqueness_different_ciphertexts(tmp_path):
    svc = EncryptionService(tmp_path / "m.key", tmp_path / "h.key")
    svc.initialize_keys(allow_create=True)
    
    pan = "ABCDE1234F"
    enc1, fp1, _ = svc.encrypt_pan(pan)
    enc2, fp2, _ = svc.encrypt_pan(pan)
    
    # Ciphertexts must be different due to unique random 96-bit nonces
    assert enc1 != enc2
    # But fingerprints must match for duplicate detection
    assert fp1 == fp2

def test_fail_closed_on_missing_key(tmp_path):
    missing_key = tmp_path / "non_existent.key"
    svc = EncryptionService(missing_key, tmp_path / "h.key")
    with pytest.raises(KeyInitializationError):
        svc.initialize_keys(allow_create=False)
