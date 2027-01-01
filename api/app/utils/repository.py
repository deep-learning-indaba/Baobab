from app import db

class BaseRepository():

    @staticmethod
    def add(model, commit=True):
        db.session.add(model)
        if commit:
            db.session.commit()
        else:
            db.session.flush()
        return model

    @staticmethod
    def add_all(models, commit=True):
        db.session.add_all(models)
        if commit:
            db.session.commit()
        else:
            db.session.flush()
        return models

    @staticmethod
    def flush():
        db.session.flush()

    @staticmethod
    def rollback():
        db.session.rollback()

    @staticmethod
    def save():
        db.session.commit()
