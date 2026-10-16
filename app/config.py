"""
Configuration settings for Personal IPO Allotment Tracker.
Strictly local-first, loopback bound (127.0.0.1).
"""
import os
from pathlib import Path
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

class Settings(BaseModel):
    app_name: str = "IPO Tracker"
    version: str = "1.0.0"
    host: str = "127.0.0.1"
    port: int = int(os.environ.get("PORT", "8090"))
    
    # Storage paths
    database_url: str = f"sqlite:///{DATA_DIR / 'ipo_tracker.db'}"
    master_key_file: Path = DATA_DIR / "master.key.dpapi"
    hmac_key_file: Path = DATA_DIR / "hmac.key.dpapi"
    
    # Automation defaults
    default_cooldown_min: float = 3.0
    default_cooldown_max: float = 6.0
    default_batch_pause: float = 10.0
    default_headless: bool = True
    default_timeout_ms: int = 30000
    
    # Official Registrar URLs
    kfin_base_url: str = "https://ipostatus.kfintech.com/"
    mufg_base_url: str = "https://in.mpms.mufg.com/Initial_Offer/public-issues.html"
    bigshare_entry_url: str = "https://www.bigshareonline.com/ipo_allotment_status.aspx"
    bigshare_servers: list[str] = [
        "https://ipo.bigshareonline.com/",
        "https://ipo1.bigshareonline.com/",
        "https://ipo2.bigshareonline.com/",
    ]
    
    # Security
    session_expire_hours: int = 24
    
settings = Settings()
