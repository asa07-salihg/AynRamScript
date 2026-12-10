# R8 rules for the window and the notification. Only the two mains are called from outside
# (by app_process); everything else, the Kotlin standard library included, is kept only where
# it is used. Names stay readable, so a stack trace in the log points at the right line.
-keep class Picker { public static void main(java.lang.String[]); }
-keep class Status { public static void main(java.lang.String[]); }
-dontobfuscate
-dontwarn kotlin.**
-dontwarn org.jetbrains.annotations.**
