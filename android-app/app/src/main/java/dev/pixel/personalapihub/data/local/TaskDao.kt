package dev.pixel.personalapihub.data.local

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Transaction

@Dao
interface TaskDao {
    @Query("SELECT * FROM cached_tasks")
    suspend fun getAll(): List<CachedTask>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertAll(tasks: List<CachedTask>)

    @Query("DELETE FROM cached_tasks")
    suspend fun clear()

    @Transaction
    suspend fun replaceAll(tasks: List<CachedTask>) {
        clear()
        insertAll(tasks)
    }
}
