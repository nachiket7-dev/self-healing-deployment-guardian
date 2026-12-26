"""The guardian for real releases: it deploys to two places on Render, watches, and switches back.

It runs as its own small server (`server.py`), without the simulator, the database or scikit-learn."""
