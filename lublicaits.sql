select
    distinct f.stock,
    coalesce(f1.percentage, 0) as "DAX / iShares Core DAX",
	coalesce(f2.percentage, 0) as "FTSE 100 / ISF",
	coalesce(f3.percentage, 0) as "MSCI Emerging Markets / EEM",
	coalesce(f4.percentage, 0) as "MSCI World / URTH",
	coalesce(f5.percentage, 0) as "NASDAQ-100 / CNDX",
	coalesce(f6.percentage, 0) as "Nikkei 225 / CNKY",
	coalesce(f7.percentage, 0) as "Russell 2000 / IWM",
	coalesce(f8.percentage, 0) as "S&P 500 / IVV",
	coalesce(f9.percentage, 0) as "STOXX Europe 600 / EXSA"
from fonds f
left join fonds f1 on f.stock = f1.stock and f1.fund = 'DAX / iShares Core DAX'
left join fonds f2 on f.stock = f2.stock and f2.fund = 'FTSE 100 / ISF'
left join fonds f3 on f.stock = f3.stock and f3.fund = 'MSCI Emerging Markets / EEM'
left join fonds f4 on f.stock = f4.stock and f4.fund = 'MSCI World / URTH'
left join fonds f5 on f.stock = f5.stock and f5.fund = 'NASDAQ-100 / CNDX'
left join fonds f6 on f.stock = f6.stock and f6.fund = 'Nikkei 225 / CNKY'
left join fonds f7 on f.stock = f7.stock and f7.fund = 'Russell 2000 / IWM'
left join fonds f8 on f.stock = f8.stock and f8.fund = 'S&P 500 / IVV'
left join fonds f9 on f.stock = f9.stock and f9.fund = 'STOXX Europe 600 / EXSA'
where f.stock in (
	select stock
    from fonds
    GROUP by stock
    having count(*) > 1
)
order by f.stock;

-- те ж саме
select
    stock,
    coalesce(sum(case when fund = 'DAX / iShares Core DAX'        then percentage end), 0) as "DAX / iShares Core DAX",
    coalesce(sum(case when fund = 'FTSE 100 / ISF'                then percentage end), 0) as "FTSE 100 / ISF",
    coalesce(sum(case when fund = 'MSCI Emerging Markets / EEM'   then percentage end), 0) as "MSCI Emerging Markets / EEM",
    coalesce(sum(case when fund = 'MSCI World / URTH'             then percentage end), 0) as "MSCI World / URTH",
    coalesce(sum(case when fund = 'NASDAQ-100 / CNDX'             then percentage end), 0) as "NASDAQ-100 / CNDX",
    coalesce(sum(case when fund = 'Nikkei 225 / CNKY'             then percentage end), 0) as "Nikkei 225 / CNKY",
    coalesce(sum(case when fund = 'Russell 2000 / IWM'            then percentage end), 0) as "Russell 2000 / IWM",
    coalesce(sum(case when fund = 'S&P 500 / IVV'                 then percentage end), 0) as "S&P 500 / IVV",
    coalesce(sum(case when fund = 'STOXX Europe 600 / EXSA'       then percentage end), 0) as "STOXX Europe 600 / EXSA"
from fonds
group by stock
having count(*) > 1
order by stock;
