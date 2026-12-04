from backend.database import Base, engine
from backend import models

def initialize_database():
    Base.metadata.create_all(bind=engine)
    print("CampusPilot AI database initialized successfully!")

if __name__ == "__main__":
    initialize_database()