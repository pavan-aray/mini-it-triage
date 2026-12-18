# exercises/pgserver.py
class _Server:
    def __init__(self, *args, **kwargs):
        pass

    def get_uri(self):
        return "postgresql://postgres:postgres@localhost:5432/mini_it_triage"

    def cleanup(self):
        pass

def get_server(data_dir, cleanup_mode="stop"):
    return _Server()   