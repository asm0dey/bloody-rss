package com.jocmp.capy.accounts.reader

import com.jocmp.capy.accounts.Source
import kotlinx.coroutines.runBlocking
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
    }
}
