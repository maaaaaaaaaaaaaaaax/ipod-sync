import importlib.util

collect_ignore = [] if importlib.util.find_spec("_gpod") else ["test_writer.py"]
