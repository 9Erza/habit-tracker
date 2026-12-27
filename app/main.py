from fastapi import FastAPI


def create_app() -> FastAPI:
    return FastAPI(title="Habit Tracker", version="0.1.0")
