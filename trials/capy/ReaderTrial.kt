package com.jocmp.capy.accounts.reader

import com.jocmp.capy.AccountPreferences
import com.jocmp.capy.InMemoryDataStore
import com.jocmp.capy.accounts.Source
import com.jocmp.readerclient.GoogleReader
import kotlinx.coroutines.runBlocking
import java.nio.file.Files
import kotlin.test.Test

/** Our own test. run.sh puts it into a copy of Capy Reader and runs it. */
class ReaderTrial {
    private val url = System.getenv("READER_SYNC_URL") ?: "http://localhost:8081/"

    @Test
    fun sync() = runBlocking {
        val name = System.getenv("READER_NAME").orEmpty()
        val password = System.getenv("READER_APP_PASSWORD").orEmpty()
        val signedIn = ReaderCredentials(name, password, url, source = Source.READER).verify().getOrThrow()
        println("signed in, token of ${signedIn.secret.length} characters")
        val preferences = AccountPreferences(InMemoryDataStore())
        preferences.password.set(signedIn.secret)
        val client = ReaderOkHttpClient.forAccount(Files.createTempDirectory("capy").toUri(), preferences) { builder, _ -> builder }
        val reader = GoogleReader.create(client, url)
        reader.subscriptionList().body()!!.subscriptions.forEach { println("${it.id} ${it.title} ${it.categories.map { c -> c.label }}") }
    }
}
