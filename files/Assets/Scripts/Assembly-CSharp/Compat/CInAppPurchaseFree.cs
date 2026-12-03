using System.Collections.Generic;
using Glu.Localization;

// Port: stands in for StoreKit (CInAppPurchaseCocoa, whose native plugin no longer exists) only in builds
// with the PORT_FREE_SHOP scripting define; other builds use CInAppPurchaseClosed. Every
// product in idt_iaps.xml is available, priced FREE, and every purchase succeeds at once. The game's
// own flow does the rest: IAPProcessor picks the product up from RetrieveProduct() within a second,
// IAPShopItem.Deliver() adds the gold, credits or boost and saves, and the purchase dialog closes.
public class CInAppPurchaseFree : ICInAppPurchase
{
	private readonly List<string> _productIds = new List<string>();

	private readonly List<string> _toDeliver = new List<string>();

	private CInAppPurchaseProduct[] _products;

	private string _productsPrice;

	private TRANSACTION_STATE _transactionState;

	public override void Init(Dictionary<string, string> products, string marketPublicKey)
	{
		_productIds.Clear();
		_productIds.AddRange(products.Keys);
		_products = null;
	}

	public override void Init(string[] products, string marketPublicKey)
	{
		_productIds.Clear();
		_productIds.AddRange(products);
		_products = null;
	}

	public override bool IsTurnedOn()
	{
		return true;
	}

	public override bool IsAvailable()
	{
		return true;
	}

	public override CInAppPurchaseProduct[] GetAvailableProducts()
	{
		if (_productIds.Count == 0)
		{
			return null;
		}
		// Built when first asked for (the strings are loaded by then) and again if the language changes.
		string price = Strings.GetString("IDS_SHOP_ITEM_FREE");
		if (_products == null || _productsPrice != price)
		{
			_productsPrice = price;
			_products = new CInAppPurchaseProduct[_productIds.Count];
			for (int i = 0; i < _productIds.Count; i++)
			{
				// No currency symbol, so IAPShopConfigItem.IsOnSale() doesn't compare it with the "$" default.
				_products[i] = new CInAppPurchaseProduct(string.Empty, string.Empty, _productIds[i], 0m, price, string.Empty, string.Empty, string.Empty);
			}
		}
		return _products;
	}

	public override void BuyProduct(string product)
	{
		if (!_productIds.Contains(product))
		{
			_transactionState = TRANSACTION_STATE.FAILED;
			TransactionFailed(product, "Unknown product", 0);
			return;
		}
		_transactionState = TRANSACTION_STATE.SUCCESS;
		_toDeliver.Add(product);
		TransactionCompleted(product);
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
		return _transactionState;
	}

	public override string RetrieveProduct()
	{
		if (_toDeliver.Count == 0)
		{
			return null;
		}
		string product = _toDeliver[0];
		_toDeliver.RemoveAt(0);
		return product;
	}

	public override int GetRetrievalQueueCount()
	{
		return _toDeliver.Count;
	}

	public override string GetRetrievalQueueItem(int index)
	{
		return _toDeliver[index];
	}

	public override void RetrievalQueueDispose(int numItems)
	{
		_toDeliver.RemoveRange(0, numItems);
	}
}
