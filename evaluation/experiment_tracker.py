import os
import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

class ExperimentTracker:
    def __init__(self):
        self.enabled = os.getenv("OBSERVABILITY_ENABLED", "true").lower() == "true"
        self.mlflow_enabled = os.getenv("MLFLOW_ENABLED", "false").lower() == "true"
        self.tracking_uri = os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
        self.is_active = False
        
        if self.enabled and self.mlflow_enabled:
            try:
                import mlflow
                mlflow.set_tracking_uri(self.tracking_uri)
                mlflow.set_experiment("pqai_rag_evaluation")
                self.mlflow = mlflow
                self.is_active = True
                logger.info("MLflow experiment tracker initialized.")
            except Exception as e:
                logger.warning(f"Failed to initialize MLflow: {e}")
                self.is_active = False
    
    def log_params(self, params: Dict[str, Any]):
        if not self.is_active:
            return
        try:
            self.mlflow.log_params(params)
        except Exception as e:
            logger.warning(f"Failed to log params to MLflow: {e}")
            
    def log_metrics(self, metrics: Dict[str, float]):
        if not self.is_active:
            return
        try:
            self.mlflow.log_metrics(metrics)
        except Exception as e:
            logger.warning(f"Failed to log metrics to MLflow: {e}")
            
    def start_run(self, run_name: str = None):
        if not self.is_active:
            # Return a dummy context manager
            class DummyRun:
                def __enter__(self): return self
                def __exit__(self, exc_type, exc_val, exc_tb): pass
            return DummyRun()
            
        try:
            return self.mlflow.start_run(run_name=run_name)
        except Exception as e:
            logger.warning(f"Failed to start MLflow run: {e}")
            class DummyRun:
                def __enter__(self): return self
                def __exit__(self, exc_type, exc_val, exc_tb): pass
            return DummyRun()
