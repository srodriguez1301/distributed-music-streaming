#!/usr/bin/env python3

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gst


import logging
import sys
from contextlib import contextmanager
import IceStorm
import Ice
from Ice import identityToString as id2str
import time
import uuid
import threading


from gst_player import GstPlayer

Ice.loadSlice('-I{} spotifice_v3.ice'.format(Ice.getSliceDir()))
import Spotifice  # type: ignore # noqa: E402

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("MediaRender")


def announce_loop(discovery_pub, proxy, interval):
    while True:
        try:
            discovery_pub.announce_server(proxy)
        except Exception as e:
            logger.warning(f"Discovery announce failed: {e}")
        time.sleep(interval)



class MediaRenderI(Spotifice.MediaRender):
    def __init__(self, player):
        self.player = player
        self.server: Spotifice.MediaServerPrx = None
        self.current_track = None

        self.current_playlist = None   # objeto Playlist cargado
        self.current_index = 0 #indice de la cancion actual        
        self.history = []  #canciones que habia antes
        self.repeat = False  # por defecto el modo repeticion esta desactivado

        self.state = Spotifice.PlaybackState.STOPPED
        self._record_history = True
        self.render_identity = None

        self.stream_manager = None
        self.session_active = False



    # Este metodo sirve para pedir una playlist al servidor y preparar la primera cancion sin reproducir. Para ello con
    # 'self.ensure_server_bound()' comprobamos que el reproductor y el servidor estan conectados, luego le pedimos al
    # servidor la playlist con su id, la guardamos en el render y empezamos por la primera cancion borrando con
    # self.history todo lo anterior y preparandola con load_track

    def load_playlist(self, playlist_id, current=None):
        self.ensure_server_bound()

        playlist = self.server.get_playlist(playlist_id)
        try:
            playlist = self.server.get_playlist(playlist_id)
        except Spotifice.PlaylistError as e:
            logger.error(f"playlist could not be loaded '{playlist_id}': {e.reason}")
            raise

        self.current_playlist = playlist
        self.current_index = 0 
        self.history = [] 

        if playlist.track_ids:
            first_track_id = playlist.track_ids[0]
            self.load_track(first_track_id, current)
        else:
            logger.warning(f" '{playlist.name}' playlist is empty")    

    def ensure_player_stopped(self):
        if self.player.is_playing():
            raise Spotifice.PlayerError(reason="Already playing")

    def ensure_server_bound(self):
        if not self.server:
            raise Spotifice.BadReference(reason="No MediaServer bound")

    # --- RenderConnectivity ---

    def bind_media_server(self, media_server, stream_manager, current=None):
        self.session_active = True
        if media_server is None:
            raise Spotifice.BadReference("media_server", "MediaServer is null")

        if stream_manager is None:
            raise Spotifice.BadReference("stream_manager", "SecureStreamManager is null")

        # Guardar las referencias
        self.server = media_server
        self.stream_manager = stream_manager

        logger.info("MediaRender bound to server and secure stream manager")


    def unbind_media_server(self, current=None):
        self.stop(current)
        self.server = None
        self.stream_manager = None
        logger.info("Unbound MediaServer")

    # --- ContentManager ---

    def load_track(self, track_id, current=None):
        self.ensure_server_bound()

        if not self.stream_manager:
            logger.warning("cannot open track: stream manager destroyed")
            return

        if self.current_track and self._record_history and self.current_track.id != track_id:
            self.history.append(self.current_track.id)

        try:
            with self.keep_playing_state(current):
                self.current_track = self.server.get_track_info(track_id)
                logger.info(f"Current track set to: {self.current_track.title}")
        except Spotifice.TrackError as e:
            logger.error(f"Error setting track: {e.reason}")
            raise


    def get_current_track(self, current=None):
        return self.current_track

    # --- PlaybackController ---

    @contextmanager
    def keep_playing_state(self, current):
        playing = self.player.is_playing()
        if playing:
            self.stop(current)
        try:
            yield
        finally:
            if playing:
                self.play(current)

    # Este metodo devuelve el estado actual del reproductor (stopped, playing, paused)
    def get_status(self, current=None):
        return Spotifice.PlaybackStatus(
            state=self.state,
            current_track_id=self.current_track.id if self.current_track else "",
            repeat=self.repeat,
        )

    # En este metodo he añadido la comprobacion de 'PAUSED' para que no empezara desde el principio, sino que reanuda donde lo dejó y actualiza el 
    # estado playing. En 'get_chunk_hook(chunk_size)' crea un identificador para comunicarse con el servidor y que no haya errores. Y añadi 
    # self.on_track_exhausted para implementar la repreticion tanto de la cancion como de la playlist
    def play(self, current=None):
        assert current or True  
        self.ensure_server_bound()

        if self.state == Spotifice.PlaybackState.PLAYING:
            logger.info("Play called while already playing: ignoring")
            return
        
        if self.state == Spotifice.PlaybackState.PAUSED:
            if self.player.pipeline:
                self.player.pipeline.set_state(Gst.State.PLAYING)
                self.state = Spotifice.PlaybackState.PLAYING
                logger.info("Resumed playback")
                return

        if not self.current_track:
            raise Spotifice.TrackError(reason="No track loaded")

        def get_chunk_hook(chunk_size):
            if not self.stream_manager:
                return b""
            
            if not self.session_active:
                logger.warning("Stream manager destroyed: ending plaback gracefully")
                return b""
            try:
                return self.stream_manager.get_audio_chunk(chunk_size)
            except Spotifice.IOError as e:
                logger.error(e)
            except Ice.ObjectNotExistException:
                logger.warning("Stream manager destroyed: ending stream gracefully")
                self.stream_manager = None
                return b""

        if self.player.is_playing():
            self.stop(current)

        try:
            self.stream_manager.open_stream(self.current_track.id)
        except Ice.ObjectNotExistException:
            logger.warning("Stream manager destroyed: stoppping playback gracefully")
            self.stop()
            return
        except Spotifice.BadIdentity as e:
            raise Spotifice.StreamError(reason="Stream setup failed")

        self.player.configure(get_chunk_hook, self.on_track_exhausted)

        if not self.player.confirm_play_starts():
            raise Spotifice.PlayerError(reason="Failed to confirm playback")

        self.state = Spotifice.PlaybackState.PLAYING
        logger.info("Playback started")


    # este metodo se ejecuta automaticamnete cuando una pista acaba. Primero comprueba si hay una pista cargada, si es asi depende de la siatuacion hace una 
    # cosa u otra:
    # SITUACION 1: hay una playlist cargada --> comprueba los indices de las pistas hasta llegar a la ultima, una vez que llega si tiene el repeat activado
    # reinicia de 0 cargando la primera cancion.
    # SITUACION 2: no hay playlist cargada --> esto significa que solo hay una cancion, entonces si repeat esta activada, repite la cancion desde el principio.
    def on_track_exhausted(self):
        if not self.current_track:
            return

        logger.info(f"Track finished: {self.current_track.id}")

        if self.current_playlist: # situacion 1
            if self.current_index + 1 < len(self.current_playlist.track_ids):
                self.current_index += 1
                next_track_id = self.current_playlist.track_ids[self.current_index]
                logger.info(f"Advancing to next track: {next_track_id}")
                self.load_track(next_track_id)
                self.play() 
            elif self.repeat:
                logger.info("Repeat ON → restarting playlist")
                self.current_index = 0
                first_track_id = self.current_playlist.track_ids[0]
                self.load_track(first_track_id)
                self.play()
            else:
                logger.info("End of playlist reached. Stopping.")
                self.stop()
            return

        if self.repeat: # situacion 2
            logger.info("Repeat ON → replaying current track")
            try:
                self.play()
            except Ice.ObjectNotExistException:
                logger.info("Stream manager destroyed: not restarting playback")
                return
            except Exception as e:
                logger.error(f"Failed to auto-replay track: {e}")
        else:
            logger.info("TRack ended")
            self.stop()



    def stop(self, current=None):
        if self.state == Spotifice.PlaybackState.STOPPED:
            return

        if not self.player.stop():
            raise Spotifice.PlayerError(reason="failed to confirm stop")
        
        if self.session_active and self.stream_manager:
            try:
                self.stream_manager.close_stream()
            except Ice.ObjectNotExistException:
                logger.info("Stream manager already destroyed on server when closing stream")
            except Exception as e:
                logger.warning(f"Warning closing stream: {e}")

        if not self.player.stop():
            raise Spotifice.PlayerError(reason="Failed to confirm stop")
        
        self.state = Spotifice.PlaybackState.STOPPED

        logger.info("Stopped")


    # pause(): suspende temporalmente la reproducción, que se reanuda invocando play(). El método stop() puede parar la reproducción aunque esté pausada.
    # Primero comprobamos que estamos conectados con el server. Si el estado = playing y llamamos a pause(), entonces estado = pause
    def pause(self, current=None):
        if not self.current_track:
            raise Spotifice.PlayerError(reason= "No track loaded")
        if not self.server:
            raise Spotifice.PlayerError(reason="No MediaServer bound")
        
        if self.state == Spotifice.PlaybackState.PLAYING:
            self.player.pause()
            self.state = Spotifice.PlaybackState.PAUSED
            logger.info("Playback paused")



    # next(): avanza a la siguiente pista de la playlist.
    # Si no hay una playlist cargada no hace nada. Si hay una siguiente pista hace current_index + 1 y carga esa nueva pista, si el indice supera el
    # tamaño total de las canciones , entonces es el final si repeat == true volvemos al principio, si repeat es == false no hace nada. Si el estado = playing, 
    # se reproduce una nueva pista. Para ello detiene la pista actual, la carag en memoria con 'load_track' y la nueva pista empieza a sonar
    def next(self, current=None):
        if not self.current_playlist:
            return

        new_index = self.current_index + 1
        if new_index >= len(self.current_playlist.track_ids):
            if not self.repeat:
                logger.info("End of playlist")
                return
            new_index = 0  

        was_playing = self.state == Spotifice.PlaybackState.PLAYING

        self.stop(current)

        self.current_index = new_index
        new_track_id = self.current_playlist.track_ids[new_index]
        self.load_track(new_track_id, current)

        if was_playing:
            self.play(current)

            

    # previous(): Vuelve a la pista anterior
    # Si antes no hay nada, no hace nada.. Si el estado es playing, reproduce la siguiente, en cambio, si esta en pause sigue en pause. Para ello he 
    # creado un registro donde se va actualizando los indices de los tracks de anteriores.
    def previous(self, current=None):
        if not self.history:
            logger.info("No previous track in history.")
            return

        prev_track_id = self.history.pop()
        was_playing = self.state == Spotifice.PlaybackState.PLAYING
        was_paused = self.state == Spotifice.PlaybackState.PAUSED

        self._record_history = False # no se guarda el indice si sobre ese tracks se hace previous porque da un resultado incorrecto
        try:
            self.load_track(prev_track_id, current)

            if self.current_playlist:
                try:
                    self.current_index = self.current_playlist.track_ids.index(prev_track_id)
                except ValueError:
                    pass
        finally:
            self._record_history = True

        if was_paused:
            self.player.pause()
            self.state = Spotifice.PlaybackState.PAUSED
            logger.info(f"Track '{prev_track_id}' loaded but kept paused.")
        elif not was_playing:
            self.state = Spotifice.PlaybackState.STOPPED
            logger.info(f"Track '{prev_track_id}' loaded but not playing.")





    # set_repeat(): activa o desactiva el modo de repeticion. 
    # Si no se especifica esta desactivado
    def set_repeat(self, repeat=None, current=None):
        if repeat is None:
            self.repeat = not self.repeat
        else:
            self.repeat = bool(repeat)
        logger.info(f"Repeat mode set to {self.repeat}")






def main(ic, player):
    properties = ic.getProperties()


    identity_str = properties.getProperty('MediaRender.Identity')
    if not identity_str:
        identity_str = str(uuid.uuid4())


    topic_manager_proxy = properties.getProperty('IceStorm.TopicManager.Proxy')
    discovery_topic = properties.getPropertyWithDefault('Discovery.TopicName', 'DiscoveryTopic')
    announce_interval = int(properties.getPropertyWithDefault('Discovery.AnnounceIntervalSecs', '15'))

    topic_mgr = IceStorm.TopicManagerPrx.checkedCast(ic.stringToProxy(topic_manager_proxy))
    if not topic_mgr:
        raise RuntimeError("Invalid IceStorm.TopicManager.Proxy")
    
    try:
        discovery = topic_mgr.retrieve(discovery_topic)
    except IceStorm.NoSuchTopic:
        discovery = topic_mgr.create(discovery_topic)

    discovery_pub = Spotifice.AnnouncePrx.uncheckedCast(discovery.getPublisher())


    servant = MediaRenderI(player)

    adapter = ic.createObjectAdapter("MediaRenderAdapter")
    proxy = adapter.add(servant, ic.stringToIdentity(identity_str))
    logger.info(f"MediaRender: {proxy}")

    adapter.activate()
    threading.Thread(target=announce_loop,args=(discovery_pub, proxy, announce_interval),daemon=True).start()
    logger.info("MediaRender discovery announcements started")
    ic.waitForShutdown()

    logger.info("Shutdown")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: media_render.py <config-file>")

    player = GstPlayer()
    player.start()
    try:
        with Ice.initialize(sys.argv[1]) as communicator:
            main(communicator, player)
    except KeyboardInterrupt:
        logger.info("Server interrupted by user.")
    finally:
        player.shutdown()
