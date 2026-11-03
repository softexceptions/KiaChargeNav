import os

# Vor dem Import von main setzen: load_dotenv() überschreibt vorhandene Variablen nicht,
# Tests laufen damit unabhängig von einer lokalen .env.
os.environ["API_KEY"] = "test-key"
os.environ["DRY_RUN"] = "false"
