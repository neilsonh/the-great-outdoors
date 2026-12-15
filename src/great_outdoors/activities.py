import importlib

ACTIVITIES = ("camping", "climbing", "hot_springs", "skiing", "trails")
SHARED = "layers"


def loaders():
    found = {}
    for package in (*ACTIVITIES, SHARED):
        for source, (module, function) in importlib.import_module(f"great_outdoors.{package}").LOADS.items():
            found[source] = (f"great_outdoors.{package}.{module}", function)
    return found


def load(source, conn, log=print, extract=None):
    module, function = loaders()[source]
    return getattr(importlib.import_module(module), function)(conn, log, *([extract] if extract else []))


def refine(activity, conn, log=print):
    return importlib.import_module(f"great_outdoors.{activity}.refine").build(conn, log)
