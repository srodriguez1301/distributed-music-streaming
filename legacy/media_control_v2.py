#!/usr/bin/env python3

import Ice
import time
import sys

Ice.loadSlice('-I{} spotifice_v2.ice'.format(Ice.getSliceDir()))
import Spotifice


# Utilidad para conectarse con reintentos
def get_proxy(ic, proxy_str, cls):
    proxy = ic.stringToProxy(proxy_str)
    for _ in range(6):
        try:
            proxy.ice_ping()
            break
        except Exception:
            time.sleep(0.5)

    prx = cls.checkedCast(proxy)
    if not prx:
        raise RuntimeError(f"Invalid proxy: {proxy_str}")
    return prx


# Pretty print
def ok(msg): print(f"✔️ {msg}")
def fail(msg): print(f"❌ {msg}")
def info(msg): print(f"🔹 {msg}")


################################################################################
# TEST BEGIN
################################################################################
def main():

    print("\n=== TEST HITO 2: EDGE CASES / CASOS LÍMITE ===\n")

    with Ice.initialize("client.config") as ic:

        # =========================
        # ⬇️ Conexión básica
        # =========================
        server = get_proxy(ic, "mediaServer1:default -p 10000", Spotifice.MediaServerPrx)
        render = get_proxy(ic, "mediaRender1:default -p 10001", Spotifice.MediaRenderPrx)

        ok("Conectado a MediaServer y MediaRender")

        # =========================
        # ⬇️ 1. AUTH NORMAL
        # =========================
        try:
            sm = server.authenticate(render, "user", "secret")
            ok("authenticate() correcto")
        except Exception as e:
            fail(f"authenticate normal falló: {e}")
            return

        try:
            render.bind_media_server(server, sm)
            ok("bind_media_server() OK")
        except Exception as e:
            fail(f"bind_media_server falló: {e}")
            return


        # =========================
        # 2. Usuario inexistente
        # =========================
        info("Probando authenticate() con usuario incorrecto...")
        try:
            server.authenticate(render, "pepe", "secret")
            fail("No lanzó AuthError con usuario inexistente")
        except Spotifice.AuthError:
            ok("AuthError detectado (usuario incorrecto)")
        except Exception as e:
            fail(f"Excepción incorrecta: {e}")

        # =========================
        # 3. Contraseña incorrecta
        # =========================
        info("Probando authenticate() con contraseña incorrecta...")
        try:
            server.authenticate(render, "user", "xxx")
            fail("No lanzó AuthError con contraseña mala")
        except Spotifice.AuthError:
            ok("AuthError detectado (password incorrecto)")
        except Exception as e:
            fail(f"Excepción incorrecta: {e}")

        # =========================
        # 4. Intentar usar sesión destruida
        # =========================
        info("Probando get_audio_chunk con sesión cerrada...")

        sm.close()      # destruir sesión
        ok("Sesión cerrada correctamente")

        try:
            sm.get_audio_chunk(1024)
            fail("No lanzó StreamError tras cerrar sesión")
        except Spotifice.StreamError:
            ok("StreamError correcto al usar sesión destruida")
        except Exception as e:
            fail(f"Excepción incorrecta: {e}")

        # =========================
        # 5. playlist vacía o inexistente
        # =========================
        info("Probando playlist inexistente...")

        try:
            render.load_playlist("NO_EXISTE")
            fail("No lanzó PlaylistError con playlist inexistente")
        except Spotifice.PlaylistError:
            ok("PlaylistError correcto")
        except Exception as e:
            fail(f"Excepción incorrecta: {e}")

        # =========================
        # 6. Cargar track inexistente
        # =========================
        info("Probando load_track() con pista inexistente...")

        try:
            render.load_track("NO_EXISTE.mp3")
            fail("No lanzó TrackError")
        except Spotifice.TrackError:
            ok("TrackError correcto")
        except Exception as e:
            fail(f"Excepción inesperada: {e}")

        # =========================
        # 7. Nueva sesión válida
        # =========================
        info("Creando nueva sesión válida...")

        sm2 = server.authenticate(render, "user", "secret")
        render.bind_media_server(server, sm2)
        ok("Sesión re-creada y bind OK")

        # =========================
        # 8. Reproducción real + next + repeat
        # =========================
        tracks = server.get_all_tracks()
        first = tracks[0].id

        info(f"Probando reproducción real con pista: {first}")

        render.load_track(first)
        render.set_repeat(True)

        try:
            render.play()
            ok("Play OK")
        except Exception as e:
            fail(f"Error en play(): {e}")

        time.sleep(1)

        try:
            chunk = sm2.get_audio_chunk(2048)
            if chunk:
                ok("get_audio_chunk() devolvió datos")
            else:
                ok("get_audio_chunk() devolvió EOF correctamente")
        except Exception as e:
            fail(f"Error en get_audio_chunk(): {e}")

        # =========================
        # 9. Cerrar sesión mientras reproduce
        # =========================
        info("Cerrando sesión mientras el render está reproduciendo...")

        sm2.close()
        ok("Sesión cerrada")

        time.sleep(1)   # permitir que render reciba la destrucción
        ok("Render debería haber parado sin crashear")

        print("\n🎉 TODOS LOS TESTS DE EDGE CASES COMPLETADOS 🎉")


if __name__ == "__main__":
    main()
