import { collection, deleteDoc, doc, getDocs, writeBatch } from 'firebase/firestore'
import { firestore } from '../firebase'

const DELETE_BATCH_SIZE = 400

export async function deleteUserData(uid: string): Promise<void> {
  if (!firestore) return

  const database = firestore
  const conversations = collection(database, 'users', uid, 'conversations')
  const snapshot = await getDocs(conversations)

  for (let index = 0; index < snapshot.docs.length; index += DELETE_BATCH_SIZE) {
    const batch = writeBatch(database)
    const chunk = snapshot.docs.slice(index, index + DELETE_BATCH_SIZE)

    for (const item of chunk) {
      batch.delete(item.ref)
    }

    await batch.commit()
  }

  await deleteDoc(doc(database, 'users', uid, 'preferences', 'settings'))
  await deleteDoc(doc(database, 'users', uid))
}
