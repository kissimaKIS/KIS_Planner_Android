package com.kisplanner.app

import java.net.InetAddress
import java.net.ServerSocket
import java.security.SecureRandom

/**
 * État du serveur Django local, partagé pendant toute la vie du processus.
 *
 * Le port est choisi au hasard (plus de port 8000 fixe, qui pouvait être déjà pris) et un jeton
 * secret protège le serveur : seules les requêtes de la WebView de l'application le connaissent.
 * Comme l'état vit dans le processus, relancer l'activité ne démarre pas un second serveur.
 */
object ServeurLocal {
    val jeton: String by lazy {
        val octets = ByteArray(32)
        SecureRandom().nextBytes(octets)
        octets.joinToString("") { "%02x".format(it) }
    }

    @Volatile var port: Int = 0
    @Volatile var demarre: Boolean = false

    val url: String get() = "http://127.0.0.1:$port/"

    /** URL qui pose le cookie d'accès dans la WebView puis redirige vers [suite] (chemin local). */
    fun urlBootstrap(suite: String = "/"): String {
        val chemin = if (suite.startsWith("/") && !suite.startsWith("//")) suite else "/"
        return url + "__bootstrap/?t=" + jeton + "&next=" + android.net.Uri.encode(chemin)
    }

    fun trouverPortLibre(): Int =
        ServerSocket(0, 0, InetAddress.getByName("127.0.0.1")).use { it.localPort }
}
