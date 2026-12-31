#!/usr/bin/env python3

import sys
from time import sleep
import IceStorm
import Ice

Ice.loadSlice('-I{} spotifice_v3.ice'.format(Ice.getSliceDir()))
import Spotifice  # type: ignore # noqa: E402


def get_proxy(ic, property, cls):
    proxy = ic.propertyToProxy(property)


    # Reintenta conexión
    for _ in range(5):
        try:
            proxy.ice_ping()
            break
        except Ice.ConnectionRefusedException:
            sleep(0.5)

    obj = cls.checkedCast(proxy)
    if obj is None:
        raise RuntimeError(f'Invalid proxy for {property}')

    return obj



class MediaFinderListenerI(Spotifice.MediaFinderListener):
    def __init__(self):
        self.found_servers = []

    def track_found(self, track_info, media_server, current=None):
        print(f"✔ Track '{track_info.id}' found on server {media_server}")
        self.found_servers.append(media_server)

    def playlist_found(self, playlist, media_server, current=None):
        print(f"✔ Playlist '{playlist.id}' found on server {media_server}")
        self.found_servers.append(media_server)




def main(ic):

    properties = ic.getProperties()

    topic_mgr_proxy = properties.getProperty('IceStorm.TopicManager.Proxy')
    finder_topic = properties.getPropertyWithDefault('Finder.TopicName', 'FinderTopic')

    topic_mgr = IceStorm.TopicManagerPrx.checkedCast(ic.stringToProxy(topic_mgr_proxy))

    finder = topic_mgr.retrieve(finder_topic)
    finder_pub = Spotifice.MediaFinderPrx.uncheckedCast(finder.getPublisher())

    adapter = ic.createObjectAdapter("MediaControlAdapter")
    listener = MediaFinderListenerI()
    listener_proxy = adapter.addWithUUID(listener)
    adapter.activate()

    print("Searching MediaServer using Finder...")
    finder_pub.find_playlist("Portal2-vol2", listener_proxy)
    sleep(2)

    if listener.found_servers:
        server = listener.found_servers[0]
        print("✔ MediaServer found via Finder")
    else:
        print("⚠ Finder did not find any server, using static proxy")
        server = get_proxy(ic, 'MediaServer.Proxy', Spotifice.MediaServerPrx)




    print("Connecting proxies...")

    #server = get_proxy(ic, 'MediaServer.Proxy', Spotifice.MediaServerPrx)
    render = get_proxy(ic, 'MediaRender.Proxy', Spotifice.MediaRenderPrx)

    print("Connected to MediaServer and MediaRender")

    # ==========================
    # AUTENTICACIÓN HITO 2
    # ==========================
    username = "user"
    password = "secret"

    print(f"\nAuthenticating as '{username}'...")
    stream_mng = server.authenticate(render, username, password)
    print("✔ Authentication OK")

    # ==========================
    #  BIND
    # ==========================
    render.bind_media_server(server, stream_mng)
    print("✔ MediaRender bound to MediaServer\n")

    # ==========================
    # Selección: playlist o pista
    # ==========================
    print("¿Qué deseas cargar?")
    print("1. Cargar PISTA")
    print("2. Cargar PLAYLIST")
    choice = input("Elige opción (1/2): ").strip()

    if choice == "1":
        # Mostrar pistas
        tracks = server.get_all_tracks()
        print("\nPistas disponibles:")
        for t in tracks:
            print(f"- {t.id}")

        track_id = input("\nIntroduce ID de la pista a cargar: ").strip()
        render.load_track(track_id)
        print(f"✔ Track '{track_id}' cargado (no reproduciendo)")

    elif choice == "2":
        # Mostrar playlists
        pls = server.get_all_playlists()
        print("\nPlaylists disponibles:")
        for p in pls:
            print(f"- {p.id} ({len(p.track_ids)} pistas)")

        playlist_id = input("\nIntroduce ID de la playlist: ").strip()
        render.load_playlist(playlist_id)
        print(f"✔Playlist '{playlist_id}' cargada (no reproduciendo)")

    else:
        print(" Opción inválida")
        return

    print("\nComandos disponibles:")
    print(" play | pause | stop | next | prev | repeat | status | exit\n")

    # ==========================
    # BUCLE DE COMANDOS
    # ==========================
    while True:
        cmd = input("Enter command: ").strip().lower()

        try:
            if cmd == "play":
                render.play()
                print("Playing...")

            elif cmd == "pause":
                render.pause()
                print("Paused.")

            elif cmd == "stop":
                render.stop()
                print("Stopped.")

            elif cmd == "next":
                render.next()
                print("Next track loaded.")

            elif cmd in ("prev", "previous"):
                render.previous()
                print("Previous track loaded.")

            elif cmd == "repeat":
                st = render.get_status()
                new_value = not st.repeat
                render.set_repeat(new_value)
                print(f" Repeat mode set to {new_value}.")

            elif cmd == "status":
                st = render.get_status()
                print("\n Player status:")
                print(f"   State: {st.state}")
                print(f"   Current track ID: {st.current_track_id}")
                print(f"   Repeat: {st.repeat}\n")

            elif cmd == "exit":
                print("Closing session...")
                stream_mng.close()
                print("✔ Session closed")
                break

            else:
                print("Unknown command. Try: play, pause, stop, next, prev, repeat, status, exit")

        except Exception as e:
            print(f"Error executing command '{cmd}': {e}")


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit("Usage: media_control_v2.py <config-file>")

    with Ice.initialize(sys.argv[1]) as ic:
        main(ic)
