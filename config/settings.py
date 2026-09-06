import os
from pathlib import Path
import yaml
from dotenv import load_dotenv

# Load environment variables from .env file into os.environ
# This is safe because .env is in .gitignore and contains local secrets.
load_dotenv()

def load_config(config_filename: str = "config.yaml") -> dict:
    """
    Loads the project's YAML configuration file.
    Note: Secrets and environment variables must be accessed via os.getenv(),
    and are deliberately not stored in the YAML file.
    """
    base_dir = Path(__file__).resolve().parent.parent
    config_path = base_dir / "config" / config_filename
    
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
        
    with open(config_path, "r", encoding="utf-8") as f:
        config_data = yaml.safe_load(f)
        
    return config_data if config_data else {}
