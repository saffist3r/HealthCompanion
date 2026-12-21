package com.saffist3r.healthcompanion.car

import android.content.Intent
import android.content.pm.ApplicationInfo
import androidx.car.app.CarAppService
import androidx.car.app.Screen
import androidx.car.app.Session
import androidx.car.app.validation.HostValidator
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner

/** Entry point Android Auto binds to; it shows one screen with the live glucose. */
class GlucoseCarAppService : CarAppService() {
    override fun createHostValidator(): HostValidator =
        if (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0) {
            HostValidator.ALLOW_ALL_HOSTS_VALIDATOR
        } else {
            HostValidator.Builder(applicationContext)
                .addAllowedHosts(androidx.car.app.R.array.hosts_allowlist_sample)
                .build()
        }

    override fun onCreateSession(): Session = GlucoseCarSession()
}

class GlucoseCarSession : Session() {
    init {
        lifecycle.addObserver(object : DefaultLifecycleObserver {
            override fun onDestroy(owner: LifecycleOwner) {
                CarGlucoseAlerts.setProjected(carContext, false)
            }
        })
    }

    override fun onCreateScreen(intent: Intent): Screen {
        CarGlucoseAlerts.setProjected(carContext, true)
        return GlucoseCarScreen(carContext)
    }
}
