import logging
from config.settings import load_config

def setup_logger(name: str) -> logging.Logger:
    """
    Initializes and returns a configured logger for the specified module name.
    Reads basic logging settings (level, format) from config.yaml.
    """
    try:
        config_data = load_config()
        log_config = config_data.get("logging", {})
        level_str = log_config.get("level", "INFO").upper()
        fmt_str = log_config.get("format", "%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    except Exception:
        # Fallback if config loading fails during early initialization
        level_str = "INFO"
        fmt_str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    # Convert string level to logging constant
    level = getattr(logging, level_str, logging.INFO)

    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    # Prevent adding multiple handlers if logger is requested multiple times
    if not logger.handlers:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        
        formatter = logging.Formatter(fmt_str)
        console_handler.setFormatter(formatter)
        
        logger.addHandler(console_handler)
        
    # Prevent propagation to the root logger to avoid duplicate logs
    logger.propagate = False
        
    return logger
