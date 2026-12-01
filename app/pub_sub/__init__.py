def PubSubClient(*args, **kwargs):
    import importlib

    mod = importlib.import_module("app.pub_sub.main")
    return mod.PubSubClient(*args, **kwargs)


def AsyncPubSubClient(*args, **kwargs):
    import importlib

    mod = importlib.import_module("app.pub_sub.async_client")
    return mod.AsyncPubSubClient(*args, **kwargs)


def handle_message(topic, payload, envelope):
    import importlib

    mod = importlib.import_module("app.pub_sub.handler")
    return mod.handle_message(topic, payload, envelope)


__all__ = ["AsyncPubSubClient", "PubSubClient", "handle_message"]
