package dev.pixel.personalapihub

import androidx.compose.runtime.compositionLocalOf

val LocalApplication = compositionLocalOf<PersonalApiHubApplication> {
    error("No PersonalApiHubApplication provided")
}
