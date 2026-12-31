#!/usr/bin/env python3

import sys
import logging
import Ice
import IceStorm
import time

import Ice
from Ice import identityToString as id2str

Ice.loadSlice('-I{} spotifice_v3.ice'.format(Ice.getSliceDir()))
import Spotifice

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("MediaDirectory")


class AnnounceListenerI(Spotifice.AnnounceListener):
    def __init__(self):
        self.media_servers = {}
        self.media_renders = {}

    # se invoca automaticamente cuando un componenete del sistema esta disponible, el metodo recibe un proxy de tipo Object*, asi que con checkedCast se
    # intenta convertir a MediaServer, si funciona, se registra como activo junto con su instante actual, si no lo hace se prueba con MediaRender
    def server_up(self, proxy, current=None):
        server = Spotifice.MediaServerPrx.checkedCast(proxy)
        if server:
            self.media_servers[server] = time.time()
            logger.info(f"MediaServer UP: {server}")
            return

        render = Spotifice.MediaRenderPrx.checkedCast(proxy)
        if render:
            self.media_renders[render] = time.time()
            logger.info(f"MediaRender UP: {render}")


    # dice que componente no esta disponible, el metodo recibe un proxy de tipo Object*, e intenta averiguar con checkedCast si es MediaServer o
    # MediaRender, si el proxy ya estaba registrado, se elimina
    def server_down(self, proxy, current=None):
        server = Spotifice.MediaServerPrx.checkedCast(proxy)
        if server and server in self.media_servers:
            del self.media_servers[server]
            logger.info(f"MediaServer DOWN: {server}")
            return

        render = Spotifice.MediaRenderPrx.checkedCast(proxy)
        if render and render in self.media_renders:
            del self.media_renders[render]
            logger.info(f"MediaRender DOWN: {render}")



class MediaDirectoryI(Spotifice.Directory):
    def __init__(self, listener):
        self.listener = listener

    # devueleve las listas de MediaServer activos
    def get_media_servers(self, current=None):
        return list(self.listener.media_servers.keys())

     # devueleve las listas de MediaRender activos
    def get_media_renders(self, current=None):
        return list(self.listener.media_renders.keys())

    

def main(ic):

    properties = ic.getProperties()

    identity = properties.getPropertyWithDefault("MediaDirectory.Identity", "directory")
    discovery_topic = properties.getPropertyWithDefault("Discovery.TopicName", "DiscoveryTopic")
    topic_mgr_proxy = properties.getProperty("IceStorm.TopicManager.Proxy")

    topic_mgr = IceStorm.TopicManagerPrx.checkedCast(ic.stringToProxy(topic_mgr_proxy))

    adapter = ic.createObjectAdapter("MediaDirectoryAdapter")

    listener = AnnounceListenerI()
    listener_prx = adapter.addWithUUID(listener)

    try:
        discovery = topic_mgr.retrieve(discovery_topic)
    except IceStorm.NoSuchTopic:
        discovery = topic_mgr.create(discovery_topic)

    servant = MediaDirectoryI(listener)
    adapter.add(servant, ic.stringToIdentity(identity))

    adapter.activate()
    discovery.subscribeAndGetPublisher({}, listener_prx)
    logger.info("MediaDirectory running")
    ic.waitForShutdown()

