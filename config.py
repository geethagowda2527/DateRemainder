class Config:
    SECRET_KEY = 'supersecretkey'
    SQLALCHEMY_DATABASE_URI = 'postgresql+psycopg2://postgres:1234@localhost/nexusboard'
    SQLALCHEMY_TRACK_MODIFICATIONS = False

