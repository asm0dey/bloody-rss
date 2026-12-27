package com.jocmp.capy.accounts.reader

import app.cash.sqldelight.driver.jdbc.sqlite.JdbcSqliteDriver
import com.jocmp.capy.AccountPreferences
import com.jocmp.capy.ArticleFilter
import com.jocmp.capy.InMemoryDataStore
import com.jocmp.capy.accounts.AddFeedResult
import com.jocmp.capy.accounts.Source
import com.jocmp.capy.common.UnauthorizedError
import com.jocmp.capy.db.Database
import com.jocmp.capy.persistence.FeedRecords
import com.jocmp.readerclient.GoogleReader
import kotlinx.coroutines.runBlocking
import java.nio.file.Files
import java.sql.DriverManager
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertIs
import kotlin.test.assertTrue

/** Our own test. run.sh puts it into a copy of Capy Reader and runs it against trials/site.sh. */
class ReaderTrial {
    private val url = System.getenv("READER_SYNC_URL") ?: "http://localhost:8081/"
    private val phone = DriverManager.getConnection("jdbc:sqlite:" + Files.createTempDirectory("capy").resolve("phone.db"))
    private val site = DriverManager.getConnection("jdbc:sqlite:" + System.getenv("READER_DB"))

    private fun java.sql.Connection.rows(sql: String): List<String> = createStatement().use { s ->
        s.executeQuery(sql).use { r -> buildList { while (r.next()) add((1..r.metaData.columnCount).joinToString("|") { r.getString(it).orEmpty() }) } }
    }

    private fun java.sql.Connection.change(sql: String) = createStatement().use { it.execute(sql) }

    /** The phone and the website must show the same feeds, folders, unread and starred articles. */
    private fun agree(step: String) {
        fun same(what: String, onPhone: String, onSite: String) {
            val there = site.rows(onSite)
            assertEquals(there, phone.rows(onPhone), "$step: $what")
            println("$step: $what agree, ${there.size}")
        }
        same("feeds", "SELECT id, title FROM feeds ORDER BY id", "SELECT 'feed/' || feed_id, coalesce(nullif(s.title, ''), f.title) FROM subscriptions s JOIN feeds f ON f.id = s.feed_id WHERE user_id = 1 ORDER BY 1")
        same("folders", "SELECT feed_id, name FROM taggings ORDER BY 1", "SELECT 'feed/' || feed_id, d.name FROM subscriptions s JOIN folders d ON d.id = s.folder_id WHERE s.user_id = 1 ORDER BY 1")
        same("unread articles", "SELECT article_id FROM article_statuses JOIN articles a ON a.id = article_id WHERE NOT read ORDER BY 1", "SELECT printf('%016x', entry_id) FROM unread WHERE user_id = 1 ORDER BY 1")
        same("starred articles", "SELECT article_id FROM article_statuses JOIN articles a ON a.id = article_id WHERE starred ORDER BY 1", "SELECT printf('%016x', entry_id) FROM starred WHERE user_id = 1 ORDER BY 1")
    }

    @Test
    fun sync() = runBlocking<Unit> {
        val name = System.getenv("READER_NAME").orEmpty()
        val password = System.getenv("READER_APP_PASSWORD").orEmpty()
        assertTrue(ReaderCredentials(name, "wrong", url, source = Source.READER).verify().isFailure)
        val signedIn = ReaderCredentials(name, password, url, source = Source.READER).verify().getOrThrow()

        val driver = JdbcSqliteDriver("jdbc:sqlite:" + phone.metaData.url.removePrefix("jdbc:sqlite:"))
        Database.Schema.create(driver)
        val database = Database(driver)
        val preferences = AccountPreferences(InMemoryDataStore())
        preferences.password.set(signedIn.secret)
        val client = ReaderOkHttpClient.forAccount(Files.createTempDirectory("capy").toUri(), preferences) { builder, _ -> builder }
        val account = ReaderAccountDelegate(Source.READER, database, GoogleReader.create(client, url), preferences)
        val feeds = FeedRecords(database)
        suspend fun sync() = account.refresh(ArticleFilter.default(), null).getOrThrow()
        fun unread() = phone.rows("SELECT article_id FROM article_statuses WHERE NOT read ORDER BY 1")

        val start = System.nanoTime()
        sync()
        println("first sync: ${(System.nanoTime() - start) / 1_000_000} ms")
        agree("first sync")
        val text = phone.rows("SELECT content_html FROM articles LIMIT 1").first()
        assertTrue(text.length > 100, text)
        if (System.getenv("READER_SIZE_ONLY") != null) return@runBlocking

        val some = unread().take(10)
        account.markRead(some).getOrThrow()
        account.addStar(some.take(3)).getOrThrow()
        assertEquals(3, site.rows("SELECT entry_id FROM starred WHERE user_id = 1").size)
        assertEquals(0, site.rows("SELECT 1 FROM unread WHERE printf('%016x', entry_id) IN (${some.joinToString { "'$it'" }})").size)
        sync()
        agree("read and starred on the phone")
        account.markUnread(some.take(2)).getOrThrow()
        account.removeStar(some.take(1)).getOrThrow()
        sync()
        agree("taken back on the phone")

        site.change("DELETE FROM unread WHERE entry_id IN (SELECT entry_id FROM unread WHERE user_id = 1 ORDER BY entry_id DESC LIMIT 5)")
        site.change("INSERT INTO starred SELECT 1, id, published FROM entries ORDER BY id DESC LIMIT 2")
        sync()
        agree("read and starred on the website")

        val boats = feeds.find("feed/2")!!
        account.updateFeed(boats, "Ships & more", listOf("Новости / 新聞 & 🦆+1")).getOrThrow()
        sync()
        agree("renamed and moved to a new folder")
        assertEquals("Ships & more", feeds.find("feed/2")!!.title)
        account.updateFolder("Новости / 新聞 & 🦆+1", "Sea").getOrThrow()
        sync()
        agree("folder renamed")
        assertTrue(account.updateFolder("Sea", "Animals").isFailure)
        account.removeFolder("Sea").getOrThrow()
        sync()
        agree("folder deleted")

        val added = account.addFeed("http://127.0.0.1:8099/", null, null)
        assertIs<AddFeedResult.Success>(added)
        println("added ${added.feed.title} ${added.feed.feedURL}")
        assertIs<AddFeedResult.Success>(account.addFeed("http://127.0.0.1:8099/bikes.xml", null, null))
        assertIs<AddFeedResult.Failure>(account.addFeed("http://127.0.0.1:8099/none.html", null, null))
        Thread.sleep(4_000)
        sync()
        agree("feed added")
        assertEquals(3, phone.rows("SELECT id FROM feeds").size)

        account.removeFeed(feeds.find("feed/1")!!).getOrThrow()
        sync()
        assertEquals(2, phone.rows("SELECT id FROM feeds").size)
        assertEquals(0, site.rows("SELECT 1 FROM subscriptions WHERE feed_id = 1").size)

        site.change("DELETE FROM app_passwords")
        val refused = account.refresh(ArticleFilter.default(), null)
        assertIs<UnauthorizedError>(refused.exceptionOrNull())
        println("revoked: Capy says that it must sign in again")
    }
}
