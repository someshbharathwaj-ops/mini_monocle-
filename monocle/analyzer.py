def analyzer(dataset):
    result=[]
    for data in dataset["dependencies"]:
        issues=[]
        name = data["name"]
        if (data["timeout_ms"] <= 0 ) :
               issues.append("invalid timeout")
        if (data["timeout_ms"] > 5000 ) :
               issues.append("Excessive timeout")
        if (data["retries"]>3) :
               issues.append("Excessive retries")
        if (data["critical"]==False) and (data["fallback"]==False):
               issues.append("missing Fallback")
        if (data["critical"]==True) or (data["fallback"]==False): 
               safe_to_fail = False
        else :
            safe_to_fail = True

        r = {"name":name,"error":issues,"safe_to_fail":safe_to_fail}
        result.append(r)             
    return  result                              