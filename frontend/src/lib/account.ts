import { collection, deleteDoc, doc, getDocs } from 'firebase/firestore'
import { firestore } from '../firebase'
import { deleteConversationTree } from './conversations/firestoreStore'

export async function deleteUserData(uid: string): Promise<void> {
  if (!firestore) return

  const database = firestore
  const conversations = collection(database, 'users', uid, 'conversations')
  const snapshot = await getDocs(conversations)

  for (const item of snapshot.docs) {
    await deleteConversationTree(database, item.ref)
  }

  await deleteDoc(doc(database, 'users', uid, 'preferences', 'settings'))
  await deleteDoc(doc(database, 'users', uid))
}
