import os

# FastAPI's TestClient sends "Host: testserver".
os.environ["TOLSTOY_ALLOWED_HOSTS"] = "localhost,127.0.0.1,testserver"
