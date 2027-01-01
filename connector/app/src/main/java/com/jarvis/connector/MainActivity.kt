package com.jarvis.connector

import android.app.Activity
import android.os.Bundle
import android.graphics.Typeface
import android.view.Gravity
import android.view.ViewGroup
import android.widget.*
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.io.IOException

class MainActivity : Activity() {
    private val client = OkHttpClient()
    private lateinit var url: EditText
    private lateinit var token: EditText
    private lateinit var task: EditText
    private lateinit var output: TextView
    private fun call(path: String, body: String? = null, method: String = "GET") {
        val base = url.text.toString().trim().trimEnd('/')
        val secret = token.text.toString().trim()
        if (!base.startsWith("https://") || secret.isBlank()) { output.text = "HTTPS Worker URL aur token set karein."; return }
        val builder = Request.Builder().url(base + path).header("Authorization", "Bearer $secret")
        if (method == "POST") builder.post((body ?: "{}").toRequestBody("application/json".toMediaType())) else builder.get()
        output.text = "Connecting…"
        client.newCall(builder.build()).enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) { runOnUiThread { output.text = "ERROR: ${e.message}" } }
            override fun onResponse(call: Call, response: Response) { val text = response.body?.string() ?: ""; runOnUiThread { output.text = "HTTP ${response.code}\n$text" } }
        })
    }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(24,28,24,24); setBackgroundColor(0xFF101820.toInt()) }
        fun label(s: String) = TextView(this).apply { text=s; textSize=16f; setTextColor(0xFFEAF6F8.toInt()); setPadding(0,12,0,6) }
        fun field(hintText: String, secret: Boolean = false) = EditText(this).apply { hint=hintText; setSingleLine(secret || hintText.contains("URL")); setTextColor(0xFFFFFFFF.toInt()); setHintTextColor(0xFF9BAEB5.toInt()); if(secret) inputType= android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD }
        box.addView(label("CONNECTOR  |  ChatGPT • Termux • GitHub").apply { textSize=21f; setTypeface(null, Typeface.BOLD) })
        box.addView(label("Cloudflare Worker HTTPS URL")); url=field("https://your-worker.workers.dev"); box.addView(url)
        box.addView(label("Connector token")); token=field("Bearer token (private)", true); box.addView(token)
        val save = Button(this).apply { text="Save connection"; setOnClickListener { getSharedPreferences("connector",0).edit().putString("url",url.text.toString()).putString("token",token.text.toString()).apply(); output.text="Settings saved on this device." } }; box.addView(save)
        getSharedPreferences("connector",0).also { url.setText(it.getString("url","")); token.setText(it.getString("token","")) }
        val health = Button(this).apply { text="Check relay"; setOnClickListener { call("/health") } }; box.addView(health)
        val status = Button(this).apply { text="Agent status"; setOnClickListener { call("/android/status") } }; box.addView(status)
        box.addView(label("Coding task")); task=field("Describe what JARVIS should code / fix"); task.minLines=3; task.maxLines=5; box.addView(task)
        val send = Button(this).apply { text="Send coding task"; setOnClickListener { val p=JSONObject().put("task",task.text.toString()).put("source","android"); call("/android/task",p.toString(),"POST") } }; box.addView(send)
        box.addView(label("Relay response")); output=TextView(this).apply { text="Connector ready. Configure Worker URL and token."; setTextColor(0xFFBDE8EF.toInt()); textSize=14f; setPadding(12,16,12,16) }; box.addView(output, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,0,1f))
        setContentView(ScrollView(this).apply { addView(box) })
    }
}
