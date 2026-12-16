import click
from flask.cli import AppGroup

from art17 import models

generate_new_factsheets_urls = AppGroup("generate_new_factsheets_urls")

DOWNLOAD_DIR = "/download/en/1/"


def get_new_link(old_link):
    # drop "library/" and the "<name>/download/en/1/" directory
    end = old_link.index(DOWNLOAD_DIR) + len(DOWNLOAD_DIR)
    start = old_link.rfind("/", 0, end - len(DOWNLOAD_DIR)) + 1
    dir_name = old_link[start:end]
    return old_link.replace("library/", "").replace(dir_name, "")


@generate_new_factsheets_urls.command("run")
@click.option(
    "-e", "--entity", type=click.Choice(["species", "habitat"]), required=True
)
def run(**kwargs):
    model_cls = (
        models.EtcDataSpeciesRegion
        if kwargs["entity"] == "species"
        else models.EtcDataHabitattypeRegion
    )
    code_attr = "speciescode" if kwargs["entity"] == "species" else "habitatcode"
    dataset_2006 = models.Dataset.query.filter_by(schema="2006").first()
    entities_2006 = model_cls.query.filter_by(dataset_id=dataset_2006.id).all()
    print(f"Number of entities 2006: {len(entities_2006)}")
    for entity in entities_2006:
        if entity.remote_url_2006:
            entity.remote_url_2006_new = get_new_link(entity.remote_url_2006)
            models.db.session.add(entity)
        else:
            print(
                f"No remote_url_2006 for {model_cls.__name__}: {getattr(entity, code_attr)}"
            )
    models.db.session.commit()
    print(f"Updated entities 2006 for {kwargs['entity']}")

    dataset_2012 = models.Dataset.query.filter_by(schema="2012").first()
    entities_2012 = model_cls.query.filter_by(dataset_id=dataset_2012.id).all()
    print(f"Number of entities 2012: {len(entities_2012)}")
    for entity in entities_2012:
        if entity.remote_url_2012:
            entity.remote_url_2012_new = get_new_link(entity.remote_url_2012)
            models.db.session.add(entity)
        else:
            print(
                f"No remote_url_2012 for {model_cls.__name__}: {getattr(entity, code_attr)}"
            )
    models.db.session.commit()
    print(f"Updated entities 2012 for {kwargs['entity']}")
