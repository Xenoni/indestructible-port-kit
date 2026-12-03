using System.Collections.Generic;

// Port: stands in for StoreKit (CInAppPurchaseCocoa, whose native plugin no longer exists) in a normal
// build. The real-money store is closed: no product is available and nothing can be bought, so currency
// and boosts are only earned in play. The game's own code handles that state: shop items and the
// post-match boost button show as unavailable, and Dialogs.IAPShop explains that the store is closed.
// Building with the PORT_FREE_SHOP scripting define uses CInAppPurchaseFree instead (see ICInAppPurchase).
public class CInAppPurchaseClosed : ICInAppPurchase
{
	public override void Init(Dictionary<string, string> products, string marketPublicKey)
	{
	}

	public override void Init(string[] products, string marketPublicKey)
	{
	}

	public override bool IsTurnedOn()
	{
		return false;
	}

	public override bool IsAvailable()
	{
		return false;
	}

	public override CInAppPurchaseProduct[] GetAvailableProducts()
	{
		return null;
	}

	public override void BuyProduct(string product)
	{
	}

	public override void RestoreCompletedTransactions()
	{
	}

	public override RESTORE_STATE GetRestoreStatus()
	{
		return RESTORE_STATE.SUCCESS_EMPTY;
	}

	public override TRANSACTION_STATE GetPurchaseTransactionStatus()
	{
		return TRANSACTION_STATE.NONE;
	}

	public override string RetrieveProduct()
	{
		return null;
	}

	public override int GetRetrievalQueueCount()
	{
		return 0;
	}

	public override string GetRetrievalQueueItem(int index)
	{
		return null;
	}

	public override void RetrievalQueueDispose(int numItems)
	{
	}
}
