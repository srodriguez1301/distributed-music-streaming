#!/usr/bin/env python3

import logging
import sys
from pathlib import Path
import json
import hashlib
import secrets
import time
import uuid
import IceStorm
import threading

from datetime import datetime, timezone

import Ice
from Ice import identityToString as id2str


Ice.loadSlice('-I{} spotifice_v3.ice'.format(Ice.getSliceDir()))
import Spotifice  # type: ignore # noqa: E402

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("MediaServer")


def verify_password(password: str, salt: str, digest: str) -> bool:
    calc = hashlib.md5((password + salt).encode('utf-8')).hexdigest()
    return secrets.compare_digest(calc, digest)

import threading

def announce_loop(discovery_pub, proxy, interval):
    while True:
        try:
            discovery_pub.announce_server(proxy)
        except Exception as e:
            logger.warning(f"Discovery announce failed: {e}")
        time.sleep(interval)



class StreamedFile:
    def __init__(self, track_info, media_dir):
        self.track = track_info
        filepath = media_dir / track_info.filename

        try:
            self.file = open(filepath, 'rb')
        except Exception as e:
            raise Spotifice.IOError(track_info.filename, f"Error opening media file: {e}")

    def read(self, size):
        return self.file.read(size)
    

    def close(self):
        try:
            if self.file:
                self.file.close()
        except Exception as e:
            logger.error(f"Error closing file for track '{self.track.id}': {e}")

    def __repr__(self):
        return f"<StreamState '{self.track.id}'>"



class SecureStreamManagerI(Spotifice.SecureStreamManager):
    def __init__(self, user_info, media_server, media_dir, session_id):
        self._user_info = user_info
        self._media_server = media_server
        self._media_dir = Path(media_dir)
        self._session_id = session_id

        self._active_stream = None
        self._closed = False



    #avisa de que la sesion esta cerrada y no se puede usar
    def _ensure_not_closed(self):
        if self._closed:
            raise Spotifice.AuthError(self._user_info.username, "Session is closed")

    # comprueba que el audio existe en el disco
    def _ensure_track_exists(self, track_id):
        track_path = self._media_dir / track_id
        if not track_path.exists():
            raise Spotifice.TrackError(track_id, "Track not found")
        

    #abre un nuevo stream. Para ello comprueba con el MediaServer que el track existe, crea un
    # StreamedFile y lo guardamos como atributo de la sesion
    def open_stream(self, track_id, current=None):
        self._ensure_not_closed()
        self._ensure_track_exists(track_id)

        if self._active_stream is not None:
            self._active_stream.close()

        track_info = Spotifice.TrackInfo(
            id=track_id,
            title=Path(track_id).stem,
            filename=track_id,
        )

        self._active_stream = StreamedFile(track_info, self._media_dir)
        logger.info(f"Opened stream for '{track_id}' in session '{self._session_id}'")


    # cierra el stream de la sesion
    def close_stream(self, current=None):
        if self._active_stream:
            self._active_stream.close()
            self._active_stream = None
            logger.info(f"Closed stream in session '{self._session_id}'")

    # lee un trozo de audio del stream activo
    def get_audio_chunk(self, chunk_size, current=None):
        self._ensure_not_closed()

        if not self._active_stream:
            raise Spotifice.StreamError(id2str(current.id), "No open stream")

        try:
            chunk = self._active_stream.read(chunk_size)
            if not chunk:
                logger.info("Track exhausted → closing stream")
                self.close_stream()
            return chunk
        except Exception as e:
            raise Spotifice.IOError(
                self._active_stream.track.filename,
                f"Error reading file: {e}",
            )
        
    # ---- Session ----

    # devuelve la info del usuario asociada a la sesion
    def get_user_info(self, current=None):
        self._ensure_not_closed()
        return self._user_info

    # cierra la sesion y destrye el objeto
    def close(self, current=None):
        if self._closed:
            return

        self.close_stream(current)
        self._closed = True

  
        current.adapter.remove(current.id)

        logger.info(f"Session '{self._session_id}' closed")








class MediaServerI(Spotifice.MediaServer):
    def __init__(self, media_dir:Path, playlist_dir: Path, users_file:Path):
        self.media_dir = media_dir
        self.playlist_dir = playlist_dir
        self.users_file = users_file

        self.tracks = {}
        self.playlists = {}  # guardo los id de las playlist
        self.load_media()
        self.load_playlists(self.playlist_dir) #cargar todas las playlist y alamcenarlas antes de iniciar
        self.active_sessions = {}
        self.load_users() 


    # sirve para validar usuario y contraseña. Para ello, comprueba que el usuario y contraseña son correctos, verifica que la autenticacion
    # es por parte del MediaRender y es correcta. Crea un objeto para ese usuario, genera un id para esa sesion y crea un objeto SecureStreamManagerI
    # para dicha sesion. Para finalizar registra el objeto como remoto, guarda la sesion en el servidor y devueleve el proxy del SecureStreamManager
    # al cliente
    def authenticate(self, media_render, username, password, current=None):
        if username not in self.users:
            raise Spotifice.AuthError(username, "Unknown user")
        
        user = self.users[username]

        salt = user["salt"]
        digest = user["digest"]

        if not verify_password(password, salt, digest):
            raise Spotifice.AuthError(username, "Invalid password")

        try:
            media_render.ice_ping()
        except Exception:
            raise Spotifice.BadReference("media_render", "Invalid MediaRender proxy")

        created_at_str = user["created_at"]  # "2025-01-01T00:00:00Z"
        dt = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
        created_at_ts = int(dt.timestamp())

        user_info = Spotifice.UserInfo(
            username=username,
            fullname=user["fullname"],
            email=user["email"],
            is_premium=user["is_premium"],
            created_at=created_at_ts,
        )


        session_id = f"session-{username}-{int(time.time())}"

        servant = SecureStreamManagerI(
            user_info,
            self,        
            self.media_dir, 
            session_id
        )

        adapter = current.adapter
        proxy = adapter.addWithUUID(servant)

        self.active_sessions[session_id] = servant

        logger.info(f"Authenticated user '{username}', session '{session_id}'")

        return Spotifice.SecureStreamManagerPrx.checkedCast(proxy)

    

    def load_users(self):
        try:
            text = self.users_file.read_text()
            self.users = json.loads(text)
            logger.info(f"Loaded {len(self.users)} users")
        except Exception as e:
            logger.error(f"Error loading users file: {e}")
            self.users = {}


    
    ## La idea de este metodo es leer todos los archivos .playlist de la carpeta playlist, meterlo en un objeto spotifice.playlist y guardarlo en  el
    ## servidor self.playlist[id]. Si no encuentra una cancion, la omite y pasa a la siguiente
    def load_playlists(self, playlist_dir: Path):
      #  playlists_dir = Path("playlists")
        if not playlist_dir.exists():
            logger.warning(f"Playlist directory '{playlist_dir}' not found")
            return

        for filepath in playlist_dir.iterdir():
            if not filepath.is_file() or filepath.suffix.lower() not in (".json", ".playlist"):
                continue

            text = filepath.read_text(encoding="utf-8") 

            data = json.loads(text)    

            from datetime import datetime
            fecha_str = data["created_at"] 
            try:
                fecha = datetime.strptime(fecha_str, "%d-%m-%Y")
                created_at = int(fecha.timestamp())
            except Exception:
                created_at = 0

            track_ids_validos = []
            for track_id in data["track_ids"]:
                if track_id in self.tracks:
                    track_ids_validos.append(track_id)
                else:
                    logger.warning(f"Pista no encontrada y omitida: {track_id}")



            playlist = Spotifice.Playlist(
                id=data["id"],
                name=data["name"],
                description=data["description"],
                owner=data["owner"],
                created_at=created_at, 
                track_ids=track_ids_validos,
            )
            self.playlists[playlist.id] = playlist 



    def ensure_track_exists(self, track_id):
        if track_id not in self.tracks:
            raise Spotifice.TrackError(track_id, "Track not found")

    def load_media(self):
        for filepath in sorted(Path(self.media_dir).iterdir()):
            if not filepath.is_file() or filepath.suffix.lower() != ".mp3":
                continue

            self.tracks[filepath.name] = self.track_info(filepath)

        logger.info(f"Load media:  {len(self.tracks)} tracks")

    @staticmethod
    def track_info(filepath):
        return  Spotifice.TrackInfo(
            id=filepath.name,
            title=filepath.stem,
            filename=filepath.name)

    # ---- MusicLibrary ----
    def get_all_tracks(self, current=None):
        return list(self.tracks.values())

    def get_track_info(self, track_id, current=None):
        self.ensure_track_exists(track_id)
        return self.tracks[track_id]
   

    # DEvuelve una lista de todas las playlists disponibles para ello devuelve todos los parametros del servidor self.playlists
    def get_all_playlists(self, current=None):
        return list(self.playlists.values())

    # devuelve la informacion de un playlist por su id, devuelve error si no la encuentra
    def get_playlist(self, playlist_id, current=None):
        try:
            return self.playlists[playlist_id]
        except KeyError:
            raise Spotifice.PlaylistError(playlist_id, "Playlist not found")



class MediaFinderI(Spotifice.MediaFinder):
    def __init__(self, server, proxy):
        self.server = server
        self.server_proxy = proxy

    # si la cancion esta, se coge la informacion de esa pista y se llama al metodo 'listener' al cual le pasas
    # el server que tiene la cancion y la informacion de la cancion 
    def find_track(self, track_id, listener, current=None):
        if track_id in self.server.tracks:
            track = self.server.tracks[track_id]
            logger.info(f"Finder: track '{track_id}' found")
            listener.track_found(track, self.server_proxy)


     # si la playlist esta, se coge la informacion de esa pista y se llama al metodo 'listener' al cual le pasas
    # el server que tiene la playlist y la informacion de la playlist 
    def find_playlist(self, playlist_id, listener, current=None):
        if playlist_id in self.server.playlists:
            playlist = self.server.playlists[playlist_id]
            logger.info(f"Finder: playlist '{playlist_id}' found")
            listener.playlist_found(playlist, self.server_proxy)






def main(ic):
    properties = ic.getProperties()
    media_dir = properties.getPropertyWithDefault('MediaServer.Content', 'media')
    playlist_dir = properties.getPropertyWithDefault('MediaServer.Playlists', 'playlists')
    users_file = properties.getPropertyWithDefault('MediaServer.UsersFile', 'users.json')

    identity_str = properties.getProperty('MediaServer.Identity')
    if not identity_str:
        identity_str = str(uuid.uuid4())

    topic_manager_proxy = properties.getProperty('IceStorm.TopicManager.Proxy')
    finder_topic = properties.getPropertyWithDefault('Finder.TopicName', 'FinderTopic')
    discovery_topic = properties.getPropertyWithDefault('Discovery.TopicName', 'DiscoveryTopic')
    announce_interval = int(properties.getPropertyWithDefault('Discovery.AnnounceIntervalSecs', '15'))

    topic_mgr = IceStorm.TopicManagerPrx.checkedCast(ic.stringToProxy(topic_manager_proxy))
    if not topic_mgr:
        raise RuntimeError("Invalid IceStorm.TopicManager.Proxy")
    
    try:
        finder = topic_mgr.retrieve(finder_topic)
    except IceStorm.NoSuchTopic:
        finder = topic_mgr.create(finder_topic)

    try:
        discovery = topic_mgr.retrieve(discovery_topic)
    except IceStorm.NoSuchTopic:
        discovery = topic_mgr.create(discovery_topic)

    discovery_pub = Spotifice.AnnouncePrx.uncheckedCast(discovery.getPublisher())




    adapter = ic.createObjectAdapter("MediaServerAdapter")
    servant = MediaServerI(Path(media_dir), Path(playlist_dir), Path(users_file))
    #proxy = adapter.add(servant, ic.stringToIdentity("mediaServer1"))
    proxy = adapter.add(servant, ic.stringToIdentity(identity_str))


    finder_adapter = ic.createObjectAdapter("")
    finder_servant = MediaFinderI(servant, proxy)
    finder_proxy = finder_adapter.addWithUUID(finder_servant)
    finder_adapter.activate()

    finder.subscribeAndGetPublisher({}, finder_proxy)
    logger.info("MediaServer subscribed to FinderTopic")

    threading.Thread(target=announce_loop, args=(discovery_pub, proxy, announce_interval),daemon=True).start()
    logger.info("MediaServer discovery announcements started")



    logger.info(f"MediaServer: {proxy}")

    adapter.activate()
    ic.waitForShutdown()

    logger.info("Shutdown")





if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: media_server.py <config-file>")

    try:
        with Ice.initialize(sys.argv[1]) as communicator:
            main(communicator)
    except KeyboardInterrupt:
        logger.info("Server interrupted by user.")