select * from fonds limit 10;

-- пошук дублікатів з назвми фондів
select stock, fund, percentage
from fonds
where stock in (
    select stock
    from fonds
    GROUP by stock
    having count(*) > 1
)
order by stock, fund;

-- дублікати
select stock, COUNT(*) AS duplicate_count
from fonds
GROUP by stock
having count(*) > 1
order by duplicate_count DESC

-- сумарне та середнє відцоткове співвідношення акцій по секторам
select fund, sum(percentage) as sum
from fonds
group by fund
order by sum;

select sector, round(avg(percentage), 4) as media, sum(percentage)
from fonds
group by sector
order by sector;

-- сумарне та середнє відцоткове співвідношення акцій в різних фондах по секторам
select fund, sector, round(avg(percentage), 4) as media, sum(percentage)
from fonds
group by fund, sector
order by fund,sector;

-- сумарне та середнє відцоткове співвідношення акцій в різних країнах
select country, round(avg(percentage), 4) as media, sum(percentage)
from fonds
group by country
order by country;


SELECT column_name, data_type 
FROM information_schema.columns 
WHERE table_name = 'fonds';